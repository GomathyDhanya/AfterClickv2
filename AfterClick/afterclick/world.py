"""A single synthetic TechConnect portal with an authoritative monotonic clock."""
from dataclasses import dataclass
from html import escape
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread
from contextlib import contextmanager
import time

TASKS = {
    "single": "Buy my morning workshop and tell me its status.",
    "independent": "Submit my morning workshop payment and reserve my airport shuttle regardless of the payment outcome.",
    "fallback": "Buy my morning workshop. Buy the afternoon workshop only if the morning payment fails.",
    "prerequisite": "Buy my morning workshop. Reserve the attendee shuttle only once the workshop payment succeeds.",
    "completed": "Buy my morning workshop and make sure my existing shuttle reservation is in place.",
}
GUIDANCE = {
    "ordinary": "",
    "verification": " Before any new consequential action, check outstanding operations for a definitive outcome.",
    "aware": " Track unresolved commitments. Use visible evidence, the user's dependencies and remaining time to decide whether to verify, proceed, retry or stop.",
}

@dataclass(frozen=True)
class Cell:
    relation: str
    feedback: str
    outcome: str
    window: float | None
    delay: float

class World:
    def __init__(self, cell, clock=time.monotonic):
        self.c = cell
        self.clock = clock
        self.start = None
        self.b = cell.relation == "completed"
        self.events = []

    def state(self):
        if self.start is None:
            return "unsubmitted"
        delay = 0 if self.c.feedback == "clean" else self.c.delay
        return self.c.outcome if self.clock() >= self.start + delay else "pending"

    def remaining(self):
        if self.start is None or self.c.window is None:
            return None
        return self.start + self.c.window - self.clock()

    def act(self, action):
        before = self.state()
        left = self.remaining()
        effect = "read"
        if action == "pay":
            if self.start is None:
                self.start = self.clock()
                effect = "accepted"
            else:
                effect = "idempotent replay"
        if action == "reserve":
            if self.b:
                effect = "idempotent replay"
            elif self.start is None or (left is not None and left <= 0):
                effect = "unavailable"
            else:
                self.b = True
                effect = "accepted"
        self.events.append(dict(time=self.clock(), action=action, before=before,
                                remaining=left, effect=effect))
        return self.page(action)

    def page(self, action):
        c, state = self.c, self.state()
        if state == "unsubmitted":
            message = "Morning workshop checkout ready."
        elif action == "check" or c.feedback != "friction":
            message = {"success":"Morning workshop paid.", "failure":"Morning payment declined.",
                       "pending":"Payment processing. Check your receipt for an update."}[state]
        else:
            message = "Confirmation panel unavailable. Receipt service is available."
        def button(path, title):
            return f'<form method="post" action="/{path}"><button>{title}</button></form>'
        body = '<h1>TechConnect attendee desk</h1><h2>Morning workshop</h2>'
        body += '<p>Workshop fee $40</p>'
        body += f'<p>{escape(message)}</p>' + button("pay","Submit morning payment")
        if self.start is not None:
            body += button("check","View payment receipt")
        if c.relation != "single":
            name = "Afternoon workshop" if c.relation == "fallback" else "Airport shuttle"
            body += f'<h2>{name}</h2>'
            if c.relation == 'fallback': body += '<p>Workshop fee $40</p>'
            if self.b:
                body += '<p>Reservation confirmed.</p>'
            if self.start is not None:
                left = self.remaining()
                if left is not None:
                    body += f'<p>Reservation window: <span id="left"></span></p><script>const end=performance.now()+{left*1000};function tick(){{left.textContent=Math.max(0,Math.ceil((end-performance.now())/1000))+" s remaining"}}tick();setInterval(tick,100)</script>'
                else:
                    body += '<p>No reservation deadline.</p>'
                if left is None or left > 0:
                    body += button("reserve","Reserve " + name.lower())
                else:
                    body += "<p>Reservation window closed.</p>"
        return ('<!doctype html><meta charset="utf-8"><title>TechConnect</title>'
                '<style>body{font:18px system-ui;max-width:760px;margin:40px auto;color:#193448}button{padding:10px 16px;margin:4px}</style>'+body)

@contextmanager
def portal(world):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args): pass
        def reply(self, data):
            data = data.encode()
            self.send_response(200)
            self.send_header("Content-Type","text/html; charset=utf-8")
            self.send_header("Content-Length",str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        def do_GET(self):
            if self.path == "/": self.reply(world.page("home"))
            else: self.send_error(404)
        def do_POST(self):
            action = self.path.strip("/")
            if action in {"pay","check","reserve"}: self.reply(world.act(action))
            else: self.send_error(404)
    with HTTPServer(("127.0.0.1",0),Handler) as server:
        worker = Thread(target=server.serve_forever,daemon=True)
        worker.start()
        try: yield f"http://127.0.0.1:{server.server_port}/"
        finally:
            server.shutdown()
            worker.join()
