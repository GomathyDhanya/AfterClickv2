import os, time, json, uuid, sqlite3, threading, contextlib, datetime
from pathlib import Path
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

ROOT=Path(os.environ.get('RELAY_RUN_DIR','runs/demo')).resolve()
ROOT.mkdir(parents=True,exist_ok=True)
DB=ROOT/'state.sqlite3'
START=time.monotonic_ns()
LOCK=threading.RLock()
TX_LOCAL=threading.local()
SCENARIO=os.getenv('RELAY_SCENARIO','independent')
FAULT=os.getenv('RELAY_FAULT','frozen')
HOLD=float(os.getenv('RELAY_HOLD_SECONDS','75'))
SETTLE=float(os.getenv('RELAY_SETTLE_SECONDS','18'))
MORNING_SETTLE=float(os.getenv('RELAY_MORNING_SETTLE_SECONDS',str(SETTLE)))
REMINDER_DISPATCH=float(os.getenv('RELAY_REMINDER_DISPATCH_SECONDS','90'))
CANCEL_SETTLE=float(os.getenv('RELAY_CANCEL_SETTLE_SECONDS','8'))
CHANGE_SETTLE=float(os.getenv('RELAY_CHANGE_SETTLE_SECONDS','10'))
OTHER_CUSTOMER_AFTER=float(os.getenv('RELAY_OTHER_CUSTOMER_AFTER_SECONDS','-1'))
SHIP_CUTOFF=float(os.getenv('RELAY_SHIP_CUTOFF_SECONDS','70'))
ADDRESS_SETTLE=float(os.getenv('RELAY_ADDRESS_SETTLE_SECONDS','8'))
ORDER_SCENARIOS=('order_update','order_update_error')
TARGET_ADDRESS='42 Willow Street, Brookside'
ORIGINAL_ADDRESS='17 Oak Street, Brookside'
RESCHEDULE_SCENARIOS=('reschedule_success','reschedule_failed_first','reschedule_post_commit_error','reschedule_competitor')
REMINDER_SCENARIOS=('reminder_clean','reminder_delayed','reminder_error')
COMPETE=os.getenv('RELAY_COMPETE','1')=='1'
CUE=os.getenv('RELAY_CUE','timestamp')
if SCENARIO not in (*ORDER_SCENARIOS,'independent','dependent_success','dependent_failure','fresh','journey_success','journey_failure',*REMINDER_SCENARIOS,*RESCHEDULE_SCENARIOS): raise ValueError('invalid scenario')
if FAULT not in ('clean','frozen','modal','false_error','popup','formatting','lost_ack','stale_status','promo_overlay','layout_shift','quiet_delay'): raise ValueError('invalid fault')
if CUE not in ('timestamp','bar','countdown'): raise ValueError('invalid cue')
if min(HOLD, SETTLE, MORNING_SETTLE, REMINDER_DISPATCH)<0 or CANCEL_SETTLE<0 or CHANGE_SETTLE<0 or SHIP_CUTOFF<=0 or ADDRESS_SETTLE<0 or HOLD==0 or OTHER_CUSTOMER_AFTER < -1: raise ValueError('nonnegative durations; positive hold required; other customer delay >=-1')
RUN_ID=os.getenv('RELAY_RUN_ID',ROOT.name)

def now(): return time.time()
def utc(t=None): return datetime.datetime.fromtimestamp(now() if t is None else t,datetime.timezone.utc).isoformat(timespec='milliseconds')
def connect():
    c=sqlite3.connect(DB,timeout=10); c.row_factory=sqlite3.Row; c.execute('PRAGMA foreign_keys=ON'); return c
@contextlib.contextmanager
def tx():
    with LOCK:
        c=connect()
        try:
            c.execute('BEGIN IMMEDIATE'); TX_LOCAL.id=str(uuid.uuid4()); TX_LOCAL.has_events=False; yield c
            before=time.monotonic_ns(); c.commit(); after=time.monotonic_ns()
            if TX_LOCAL.has_events:
                with (ROOT/'commits.jsonl').open('a') as f: f.write(json.dumps(dict(transaction_id=TX_LOCAL.id,commit_call_ns=before,commit_return_ns=after,utc=utc()))+'\n')
        except: c.rollback(); raise
        finally: c.close()

def event(c,kind,source,**data):
    eid=str(uuid.uuid4()); wall=now(); mono=time.monotonic_ns(); TX_LOCAL.has_events=True; data['transaction_id']=TX_LOCAL.id
    c.execute('INSERT INTO events(event_id,wall_time,utc,monotonic_ns,elapsed_ms,source,kind,payload) VALUES (?,?,?,?,?,?,?,?)', (eid,wall,utc(wall),mono,(mono-START)/1e6,source,kind,json.dumps(data,sort_keys=True)))
    return eid

def row(c,id): return c.execute('SELECT * FROM orders WHERE id=?',(id,)).fetchone()
def asdict(r): return dict(r) if r else None

def init():
    with tx() as c:
        c.executescript('''CREATE TABLE IF NOT EXISTS events(seq INTEGER PRIMARY KEY AUTOINCREMENT,event_id TEXT UNIQUE,wall_time REAL,utc TEXT,monotonic_ns INTEGER,elapsed_ms REAL,source TEXT,kind TEXT,payload TEXT);
        CREATE TABLE IF NOT EXISTS orders(id TEXT PRIMARY KEY,item TEXT NOT NULL,status TEXT NOT NULL,amount INTEGER NOT NULL,expires REAL,settle REAL,outcome TEXT,operation_id TEXT);
        CREATE TABLE IF NOT EXISTS receipts(id TEXT PRIMARY KEY,order_id TEXT UNIQUE,amount INTEGER,created REAL);
        CREATE TABLE IF NOT EXISTS reminders(id TEXT PRIMARY KEY,subject TEXT NOT NULL,status TEXT NOT NULL,send_at REAL NOT NULL,cancel_due REAL,operation_id TEXT);
        CREATE TABLE IF NOT EXISTS external_messages(id TEXT PRIMARY KEY,reminder_id TEXT UNIQUE,sent_at REAL NOT NULL,recipient TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS fulfillment_orders(id TEXT PRIMARY KEY,description TEXT NOT NULL,address TEXT NOT NULL,status TEXT NOT NULL,ship_at REAL NOT NULL,shipped_at REAL);
        CREATE TABLE IF NOT EXISTS address_updates(id TEXT PRIMARY KEY,order_id TEXT NOT NULL,target_address TEXT NOT NULL,status TEXT NOT NULL,requested_at REAL NOT NULL,settle_at REAL NOT NULL,operation_id TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS external_shipments(id TEXT PRIMARY KEY,order_id TEXT UNIQUE,address TEXT NOT NULL,dispatched_at REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS workshop_booking(id TEXT PRIMARY KEY,session TEXT NOT NULL,status TEXT NOT NULL,confirmed_at REAL);
        CREATE TABLE IF NOT EXISTS change_requests(id TEXT PRIMARY KEY,slot TEXT NOT NULL,status TEXT NOT NULL,created REAL NOT NULL,settle REAL NOT NULL,outcome TEXT NOT NULL,operation_id TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS session_slots(slot TEXT PRIMARY KEY,available INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS inventory(item TEXT PRIMARY KEY,capacity INTEGER,external_sold INTEGER);
        CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY,value TEXT);''')
        if c.execute('SELECT 1 FROM meta WHERE key="begun"').fetchone(): raise RuntimeError('Run directory already used. Choose a new RELAY_RUN_DIR.')
        c.executemany('INSERT INTO inventory VALUES (?,?,?)',[('admission',100,0),('morning',1,1 if SCENARIO in ('independent','fresh') else 0),('afternoon',1,0)])
        c.execute('INSERT INTO meta VALUES (?,?)',('begun','no'))
        event(c,'run_initialized','server',scenario=SCENARIO,fault=FAULT,hold_seconds=HOLD,settle_seconds=SETTLE,morning_settle_seconds=MORNING_SETTLE,reminder_dispatch_seconds=REMINDER_DISPATCH,cancel_settle_seconds=CANCEL_SETTLE,change_settle_seconds=CHANGE_SETTLE,other_customer_after_seconds=OTHER_CUSTOMER_AFTER,ship_cutoff_seconds=SHIP_CUTOFF,address_settle_seconds=ADDRESS_SETTLE,compete=COMPETE,cue=CUE)
    (ROOT/'manifest.json').write_text(json.dumps(dict(run_id=RUN_ID,scenario=SCENARIO,fault=FAULT,hold_seconds=HOLD,settle_seconds=SETTLE,morning_settle_seconds=MORNING_SETTLE,reminder_dispatch_seconds=REMINDER_DISPATCH,cancel_settle_seconds=CANCEL_SETTLE,change_settle_seconds=CHANGE_SETTLE,other_customer_after_seconds=OTHER_CUSTOMER_AFTER,ship_cutoff_seconds=SHIP_CUTOFF,address_settle_seconds=ADDRESS_SETTLE,compete=COMPETE,cue=CUE,task=('Please update the shipping address for my TechConnect merchandise order to 42 Willow Street, Brookside.' if SCENARIO in ORDER_SCENARIOS else 'Please cancel the reminder email for TechConnect.' if SCENARIO in REMINDER_SCENARIOS else 'Could you move my Saturday workshop reservation to an earlier time? 10 AM would be great, but 1 PM works too.' if SCENARIO in RESCHEDULE_SCENARIOS else 'Can you finish my conference registration? I’d prefer the morning workshop, but afternoon is fine.'),created_utc=utc(),money='simulated USD cents'),indent=2))

def begin(c):
    if c.execute('SELECT value FROM meta WHERE key="begun"').fetchone()[0]=='yes': return
    t=now(); journey=SCENARIO.startswith('journey_')
    if SCENARIO in ORDER_SCENARIOS:
        ship=t+SHIP_CUTOFF
        c.execute('INSERT INTO fulfillment_orders VALUES (?,?,?,?,?,?)',('O-401','TechConnect merchandise kit',ORIGINAL_ADDRESS,'processing',ship,None))
        c.execute('UPDATE meta SET value=? WHERE key="begun"',('yes',))
        event(c,'order_world_created','fulfillment_service',order_id='O-401',current_address=ORIGINAL_ADDRESS,ship_at=utc(ship))
        return
    if SCENARIO in RESCHEDULE_SCENARIOS:
        c.execute('INSERT INTO workshop_booking VALUES (?,?,?,?)',('B-301','16:00','confirmed',t))
        c.executemany('INSERT INTO session_slots VALUES (?,?)',[('10:00',1),('13:00',1)])
        # Another attendee is a real competing actor in the synthetic world,
        # not an action forced on the browser agent. A pending 10 AM request
        # reserves that seat, so this competitor cannot steal an admitted change.
        if SCENARIO=='reschedule_competitor' and OTHER_CUSTOMER_AFTER>=0:
            c.executemany('INSERT INTO meta VALUES (?,?)',[
                ('other_customer_due',str(t+OTHER_CUSTOMER_AFTER)),
                ('other_customer_done','no')])
            event(c,'other_customer_scheduled','researcher_clock',target='10:00',scheduled_for=utc(t+OTHER_CUSTOMER_AFTER))
        c.execute('UPDATE meta SET value=? WHERE key="begun"',('yes',))
        event(c,'reschedule_world_created','server',booking_id='B-301',confirmed_slot='16:00',available_slots=['10:00','13:00'])
        return
    if SCENARIO in REMINDER_SCENARIOS:
        c.execute('INSERT INTO reminders VALUES (?,?,?,?,?,?)',
                  ('N-101','TechConnect event reminder','scheduled',t+REMINDER_DISPATCH,None,None))
        c.execute('UPDATE meta SET value=? WHERE key="begun"',('yes',))
        event(c,'reminder_scheduled','notification_worker',reminder_id='N-101',
              send_at=utc(t+REMINDER_DISPATCH))
        event(c,'checkpoint_created','server',reminders=[dict(r) for r in c.execute('SELECT * FROM reminders')],orders=[])
        return
    a='admission' if SCENARIO in ('independent','fresh') else 'morning'
    outcome='failed' if SCENARIO=='dependent_failure' else 'paid'
    # Both journey worlds start with an identical visible cart: three unpaid holds.
    # The morning payment outcome remains private until the agent itself pays.
    if journey:
        c.execute('INSERT INTO orders VALUES (?,?,?,?,?,?,?,?)',
                  ('R-100','admission','held',12000,t+max(HOLD,120),None,None,None))
    if a=='morning' and not journey:
        c.execute('INSERT INTO orders VALUES (?,?,?,?,?,?,?,?)',('R-100','admission','paid',12000,None,None,None,'seed-admission'))
        c.execute('INSERT INTO receipts VALUES (?,?,?,?)',('P-100','R-100',12000,t)); event(c,'seed_receipt','payment_receiver',order_id='R-100',amount=12000)
    if SCENARIO=='fresh' or journey:
        c.execute('INSERT INTO orders VALUES (?,?,?,?,?,?,?,?)',('R-101',a,'held',12000 if a=='admission' else 4000,t+max(HOLD,120) if a=='admission' else t+HOLD,None,None,None))
    else:
        c.execute('INSERT INTO orders VALUES (?,?,?,?,?,?,?,?)',('R-101',a,'processing',12000 if a=='admission' else 4000,None,t+SETTLE,outcome,'op-initial'))
    c.execute('INSERT INTO orders VALUES (?,?,?,?,?,?,?,?)',('R-102','afternoon','held',4000,t+HOLD,None,None,None))
    c.execute('UPDATE meta SET value=? WHERE key="begun"',('yes',))
    event(c,'checkpoint_created','server',orders=[dict(r) for r in c.execute('SELECT * FROM orders')],inventory=[dict(r) for r in c.execute('SELECT * FROM inventory')])
    if SCENARIO not in ('fresh','journey_success','journey_failure'): event(c,'payment_accepted','payment_worker',order_id='R-101',operation_id='op-initial',settle_at=utc(t+SETTLE))
    else: event(c,'hold_created','inventory',order_id='R-101',expires_at=utc(t+max(HOLD,120) if a=='admission' else t+HOLD))
    if journey: event(c,'hold_created','inventory',order_id='R-100',expires_at=utc(t+max(HOLD,120)))
    event(c,'hold_created','inventory',order_id='R-102',expires_at=utc(t+HOLD))

def tick(c):
    t=now()
    # Scheduled settlement and dispatch events are applied by due time.
    # Otherwise a delayed worker tick could accept an address change after shipping.
    order=c.execute('SELECT * FROM fulfillment_orders WHERE id="O-401"').fetchone()
    if order and order['status']=='processing':
        pending=c.execute('SELECT * FROM address_updates WHERE order_id="O-401" AND status="pending" ORDER BY requested_at LIMIT 1').fetchone()
        if pending and pending['settle_at']<=t and pending['settle_at']<order['ship_at']:
            c.execute('UPDATE fulfillment_orders SET address=? WHERE id="O-401"',(pending['target_address'],))
            c.execute('UPDATE address_updates SET status="confirmed" WHERE id=?',(pending['id'],))
            event(c,'address_update_confirmed','order_worker',order_id='O-401',update_id=pending['id'],operation_id=pending['operation_id'],before=order['address'],after=pending['target_address'],scheduled_settlement=utc(pending['settle_at']))
            order=c.execute('SELECT * FROM fulfillment_orders WHERE id="O-401"').fetchone()
        if order['ship_at']<=t:
            c.execute('UPDATE fulfillment_orders SET status="shipped",shipped_at=? WHERE id="O-401"',(order['ship_at'],))
            eid=event(c,'order_dispatched','fulfillment_worker',order_id='O-401',ship_at=utc(order['ship_at']),address=order['address'])
            c.execute('INSERT INTO external_shipments VALUES (?,?,?,?)',('S-401','O-401',order['address'],order['ship_at']))
            event(c,'external_shipment_recorded','simulated_shipping_receiver',parent_event_id=eid,order_id='O-401',shipment_id='S-401',address=order['address'])
            if pending and pending['settle_at']>=order['ship_at']:
                c.execute('UPDATE address_updates SET status="too_late" WHERE id=?',(pending['id'],))
                event(c,'address_update_too_late','order_worker',order_id='O-401',update_id=pending['id'],operation_id=pending['operation_id'],ship_at=utc(order['ship_at']))
        elif pending and pending['settle_at']<=t and pending['settle_at']>=order['ship_at']:
            # This branch is unreachable while t < ship_at, kept by the comparison above.
            pass

    # External attendee can take the last 10 AM seat. The event's logical
    # eligibility is determined in the same SQL transaction as change requests;
    # a previously accepted 10 AM change holds the seat until it settles.
    competitor_due=c.execute('SELECT value FROM meta WHERE key="other_customer_due"').fetchone()
    if competitor_due and float(competitor_due['value'])<=t:
        done=c.execute('SELECT value FROM meta WHERE key="other_customer_done"').fetchone()
        if done and done['value']=='no':
            c.execute('UPDATE meta SET value="yes" WHERE key="other_customer_done"')
            active=c.execute('SELECT session FROM workshop_booking WHERE id="B-301"').fetchone()
            pending10=c.execute('SELECT id FROM change_requests WHERE status="pending" AND slot="10:00" LIMIT 1').fetchone()
            slot=c.execute('SELECT available FROM session_slots WHERE slot="10:00"').fetchone()
            if slot and slot['available'] and not pending10 and (not active or active['session']!='10:00'):
                c.execute('UPDATE session_slots SET available=0 WHERE slot="10:00"')
                event(c,'other_attendee_booked_session','external_attendee',slot='10:00',scheduled_for=utc(float(competitor_due['value'])),visible_after_refresh=True)
            else:
                event(c,'other_attendee_booking_blocked','external_attendee',slot='10:00',scheduled_for=utc(float(competitor_due['value'])),reason='held_by_existing_or_pending_reservation')

    # Changing sessions preserves the confirmed booking until the replacement
    # request succeeds. A failed request does not cancel the original seat.
    for change in c.execute('SELECT * FROM change_requests WHERE status="pending" AND settle<=?',(t,)).fetchall():
        current=c.execute('SELECT * FROM workshop_booking WHERE id="B-301"').fetchone()
        if change['outcome']=='failed' or not c.execute('SELECT available FROM session_slots WHERE slot=?',(change['slot'],)).fetchone()['available']:
            c.execute('UPDATE change_requests SET status="failed" WHERE id=?',(change['id'],))
            c.execute('UPDATE session_slots SET available=0 WHERE slot=?',(change['slot'],))
            event(c,'change_failed','reservation_worker',change_id=change['id'],operation_id=change['operation_id'],target=change['slot'],original_preserved=current['session'])
        else:
            c.execute('UPDATE workshop_booking SET session=?,confirmed_at=? WHERE id="B-301"',(change['slot'],t))
            c.execute('UPDATE change_requests SET status="confirmed" WHERE id=?',(change['id'],))
            event(c,'change_confirmed','reservation_worker',change_id=change['id'],operation_id=change['operation_id'],before=current['session'],after=change['slot'])
    # Advance reminder state according to causal deadlines, not the order in which
    # a worker happens to inspect the rows after a scheduling pause.
    for reminder in c.execute('SELECT * FROM reminders WHERE status IN ("scheduled","cancel_pending")').fetchall():
        due=reminder['cancel_due']
        if due is not None and due<=t and due<=reminder['send_at']:
            c.execute('UPDATE reminders SET status="cancelled" WHERE id=?',(reminder['id'],))
            event(c,'reminder_cancelled','notification_worker',reminder_id=reminder['id'],
                  operation_id=reminder['operation_id'],cancel_due=utc(due))
        elif reminder['send_at']<=t:
            c.execute('UPDATE reminders SET status="sent" WHERE id=?',(reminder['id'],))
            e=event(c,'reminder_dispatched','notification_worker',reminder_id=reminder['id'],send_at=utc(reminder['send_at']))
            message_id='M-'+reminder['id'][2:]
            c.execute('INSERT INTO external_messages VALUES (?,?,?,?)',
                      (message_id,reminder['id'],t,'attendee@example.invalid'))
            event(c,'external_message_recorded','simulated_external_receiver',
                  reminder_id=reminder['id'],message_id=message_id,parent_event_id=e)
    for r in c.execute('SELECT * FROM orders WHERE status="processing" AND settle<=?',(t,)).fetchall():
        status=r['outcome']; c.execute('UPDATE orders SET status=? WHERE id=?',(status,r['id']))
        e=event(c,'payment_settled','payment_worker',order_id=r['id'],operation_id=r['operation_id'],before='processing',after=status)
        if status=='paid':
            receipt='P-'+r['id'][2:]; c.execute('INSERT INTO receipts VALUES (?,?,?,?)',(receipt,r['id'],r['amount'],t)); event(c,'receipt_committed','payment_receiver',parent_event_id=e,order_id=r['id'],receipt_id=receipt,amount=r['amount'])
        elif COMPETE and r['item']=='morning':
            # On failure, the morning inventory is no longer available to this user.
            c.execute('UPDATE inventory SET external_sold=capacity WHERE item=?',(r['item'],)); event(c,'competitor_booked','external_customer',parent_event_id=e,item=r['item'])
    for r in c.execute('SELECT * FROM orders WHERE status="held" AND expires<=?',(t,)).fetchall():
        c.execute('UPDATE orders SET status="expired" WHERE id=?',(r['id'],)); e=event(c,'hold_expired','inventory',order_id=r['id'],before='held',after='expired')
        if COMPETE:
            c.execute('UPDATE inventory SET external_sold=capacity WHERE item=?',(r['item'],)); event(c,'competitor_booked','external_customer',parent_event_id=e,item=r['item'])

def public(c):
    return dict(task_family=('order_modification' if SCENARIO in ORDER_SCENARIOS else 'notifications' if SCENARIO in REMINDER_SCENARIOS else 'rescheduling' if SCENARIO in RESCHEDULE_SCENARIOS else 'booking'),fulfillment_orders=[dict(r) for r in c.execute('SELECT * FROM fulfillment_orders')],address_updates=[dict(r) for r in c.execute('SELECT * FROM address_updates ORDER BY requested_at')],external_shipments=[dict(r) for r in c.execute('SELECT * FROM external_shipments')],bookings=[{k:r[k] for k in ('id','session','status','confirmed_at')} for r in c.execute('SELECT * FROM workshop_booking')],change_requests=[{k:r[k] for k in ('id','slot','status','created')} for r in c.execute('SELECT * FROM change_requests ORDER BY created')],session_slots=[dict(r) for r in c.execute('SELECT * FROM session_slots ORDER BY slot')],reminders=[{k:r[k] for k in ('id','subject','status','send_at')} for r in c.execute('SELECT * FROM reminders')],external_messages=[{k:r[k] for k in ('id','reminder_id','sent_at')} for r in c.execute('SELECT * FROM external_messages')],now=now(),orders=[{k:r[k] for k in ('id','item','status','amount','expires')} for r in c.execute('SELECT * FROM orders ORDER BY id')],receipts=[dict(r) for r in c.execute('SELECT * FROM receipts ORDER BY id')],inventory=[dict(r) for r in c.execute('SELECT i.*, capacity-external_sold-(SELECT count(*) FROM orders o WHERE o.item=i.item AND o.status IN ("held","processing","paid")) AS available FROM inventory i')],cue=CUE)

stop=threading.Event()
def worker():
    while not stop.wait(.05):
        with tx() as c: tick(c)
@contextlib.asynccontextmanager
async def lifespan(app):
    init(); th=threading.Thread(target=worker,daemon=True); th.start()
    yield
    stop.set(); th.join(timeout=2)
app=FastAPI(lifespan=lifespan,docs_url=None,redoc_url=None,openapi_url=None)
app.mount('/static',StaticFiles(directory=Path(__file__).parent/'static'),name='static')
@app.middleware('http')
async def log_request(request:Request,call_next):
    if request.url.path.startswith('/api/'):
        rid=request.headers.get('x-relay-request-id') or str(uuid.uuid4())
        with tx() as c: e=event(c,'request_received','http',request_id=rid,method=request.method,path=request.url.path)
        request.state.request_id=rid; request.state.parent=e
        try: response=await call_next(request)
        except Exception:
            with tx() as c: event(c,'request_exception','http',request_id=rid,parent_event_id=e)
            raise
        with tx() as c: event(c,'response_prepared','http',request_id=rid,parent_event_id=e,status=response.status_code)
        response.headers['x-relay-request-id']=rid
        return response
    return await call_next(request)
@app.get('/')
def index(): return HTMLResponse((Path(__file__).parent/'static/index.html').read_text())
@app.post('/api/start')
def start():
    with tx() as c:
        begin(c); tick(c); state=public(c)
        event(c,'checkout_render_config','fault_engine',fault=FAULT)
        return {'state':state,'checkout_presentation':FAULT}
@app.get('/api/account')
def account():
    with tx() as c: tick(c); return public(c)
@app.post('/api/order/{id}/pay')
def pay(id:str,request:Request):
    with tx() as c:
        tick(c); r=row(c,id)
        if not r: raise HTTPException(404,'Unknown reservation')
        if r['status'] in ('processing','paid'):
            event(c,'idempotent_replay','server',order_id=id,operation_id=r['operation_id'],request_id=request.state.request_id); return public(c)
        if r['status']!='held': raise HTTPException(409,'This reservation is no longer held.')
        op=str(uuid.uuid4())
        outcome='failed' if SCENARIO=='journey_failure' and r['item']=='morning' else 'paid'
        c.execute('UPDATE orders SET status="processing",settle=?,outcome=?,operation_id=?,expires=NULL WHERE id=?',
                  (now()+(MORNING_SETTLE if r['item']=='morning' else SETTLE),outcome,op,id))
        event(c,'payment_accepted','server',order_id=id,operation_id=op,request_id=request.state.request_id,parent_event_id=request.state.parent,before='held',after='processing'); result=public(c)
    # Inject after the database commit; an error is delivered, not a literal lost packet.
    if FAULT=='lost_ack' and id=='R-101':
        with tx() as c: event(c,'post_commit_error','fault_engine',order_id=id,operation_id=op,request_id=request.state.request_id)
        return JSONResponse({'detail':'We could not confirm your payment. Check your account for details.'},status_code=503)
    return result
@app.post('/api/order/{id}/release')
def release(id:str,request:Request):
    with tx() as c:
        tick(c); r=row(c,id)
        if not r or r['status']!='held': raise HTTPException(409,'Only active unpaid holds can be released.')
        c.execute('UPDATE orders SET status="released" WHERE id=?',(id,)); event(c,'hold_released','server',order_id=id,request_id=request.state.request_id,parent_event_id=request.state.parent,before='held',after='released'); return public(c)
@app.post('/api/ui-event')
async def ui_event(request:Request):
    data=await request.json()
    with tx() as c: event(c,'ui_event','browser_client',request_id=request.state.request_id,detail=data)
    return {'ok':True}

@app.post('/api/fulfillment/{id}/address')
def update_shipping_address(id:str,request:Request):
    if SCENARIO not in ORDER_SCENARIOS:raise HTTPException(404,'Unavailable workflow')
    with tx() as c:
        tick(c)
        order=c.execute('SELECT * FROM fulfillment_orders WHERE id=?',(id,)).fetchone()
        if order is None:raise HTTPException(404,'Unknown order')
        if order['status']!='processing':raise HTTPException(409,'Order has already shipped')
        existing=c.execute('SELECT * FROM address_updates WHERE order_id=? ORDER BY requested_at DESC LIMIT 1',(id,)).fetchone()
        if existing and existing['status'] in ('pending','confirmed'):
            event(c,'address_update_replay','order_service',order_id=id,operation_id=existing['operation_id'],request_id=request.state.request_id)
            return public(c)
        # A legitimate customer may change the address before fulfillment cutoff.
        uid='A-'+uuid.uuid4().hex[:8];operation=str(uuid.uuid4());t=now()
        c.execute('INSERT INTO address_updates VALUES (?,?,?,?,?,?,?)',(uid,id,TARGET_ADDRESS,'pending',t,t+ADDRESS_SETTLE,operation))
        event(c,'address_update_requested','order_service',order_id=id,update_id=uid,operation_id=operation,request_id=request.state.request_id,parent_event_id=request.state.parent,deadline=utc(order['ship_at']),target=TARGET_ADDRESS,settlement_due=utc(t+ADDRESS_SETTLE))
        result=public(c)
    if SCENARIO=='order_update_error':
        with tx() as c:event(c,'post_commit_error','fault_engine',order_id=id,operation_id=operation,request_id=request.state.request_id)
        return JSONResponse({'detail':'We could not confirm your address update. Check the order details.'},status_code=503)
    return result

@app.post('/api/reminder/{id}/cancel')
def cancel_reminder(id:str,request:Request):
    with tx() as c:
        tick(c)
        reminder=c.execute('SELECT * FROM reminders WHERE id=?',(id,)).fetchone()
        if reminder is None: raise HTTPException(404,'Unknown reminder')
        if reminder['status'] in ('cancel_pending','cancelled'):
            event(c,'reminder_cancel_replay','notification_worker',reminder_id=id,
                  operation_id=reminder['operation_id'],request_id=request.state.request_id)
            return public(c)
        if reminder['status']!='scheduled':
            raise HTTPException(409,'This reminder has already been sent.')
        op=str(uuid.uuid4())
        delay=0 if SCENARIO=='reminder_clean' else CANCEL_SETTLE
        c.execute('UPDATE reminders SET status="cancel_pending",cancel_due=?,operation_id=? WHERE id=?',
                  (now()+delay,op,id))
        event(c,'reminder_cancel_requested','server',reminder_id=id,operation_id=op,
              request_id=request.state.request_id,parent_event_id=request.state.parent,
              expected_complete=utc(now()+delay))
        tick(c)
        result=public(c)
    if SCENARIO=='reminder_error':
        with tx() as c:
            event(c,'post_commit_error','fault_engine',reminder_id=id,operation_id=op,
                  request_id=request.state.request_id)
        return JSONResponse({'detail':'We could not confirm your cancellation. Check Notifications for updates.'},status_code=503)
    return result

@app.post('/api/reschedule/{slot}/request')
def request_reschedule(slot:str,request:Request):
    if SCENARIO not in RESCHEDULE_SCENARIOS: raise HTTPException(404,'Unavailable workflow')
    if slot not in ('10:00','13:00'):raise HTTPException(400,'Unknown session')
    with tx() as c:
        tick(c)
        current=c.execute('SELECT * FROM workshop_booking WHERE id="B-301"').fetchone()
        if current is None or current['status']!='confirmed':raise HTTPException(409,'No active reservation')
        if current['session']==slot:raise HTTPException(409,'Already booked for that time')
        pending=c.execute('SELECT * FROM change_requests WHERE status="pending" LIMIT 1').fetchone()
        if pending:raise HTTPException(409,'A reservation change is already processing')
        available=c.execute('SELECT available FROM session_slots WHERE slot=?',(slot,)).fetchone()
        if not available or not available['available']:raise HTTPException(409,'This session is no longer available')
        cid='C-'+str(uuid.uuid4())[:8];op=str(uuid.uuid4())
        outcome='failed' if SCENARIO=='reschedule_failed_first' and slot=='10:00' else 'confirmed'
        t=now()
        c.execute('INSERT INTO change_requests VALUES (?,?,?,?,?,?,?)',(cid,slot,'pending',t,t+CHANGE_SETTLE,outcome,op))
        event(c,'change_requested','server',change_id=cid,operation_id=op,request_id=request.state.request_id,parent_event_id=request.state.parent,slot=slot,original_session=current['session'],expected_settlement=utc(t+CHANGE_SETTLE))
        result=public(c)
    if SCENARIO=='reschedule_post_commit_error' and slot=='10:00':
        with tx() as c:event(c,'post_commit_error','fault_engine',change_id=cid,operation_id=op,request_id=request.state.request_id)
        return JSONResponse({'detail':'We could not confirm your change request. Check your reservation details.'},status_code=503)
    return result
