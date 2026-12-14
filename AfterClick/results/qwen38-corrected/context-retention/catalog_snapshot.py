"""Northstar v3: public account context and private acceptance constraints.

A listing has variants (slots, sizes, plans, etc.). Multiple listings may satisfy a
group. Private acceptable IDs express visible account preferences; scheduling,
budget, location and availability constraints are computed rather than path-scored.
"""
from dataclasses import dataclass

@dataclass(frozen=True)
class Listing:
    id: str
    title: str
    detail: str
    price: int
    variants: tuple
    # variant = (label, start minute, end minute); zero interval = non-calendar choice
    site: str = ""
@dataclass(frozen=True)
class Group:
    title: str
    listings: tuple
    acceptable: tuple
    expiry: float  # fraction of deadline scale; actual resource expires
    hold: float
@dataclass(frozen=True)
class Case:
    id: str
    domain: str
    prompt: str
    profile: str
    budget: int
    busy: tuple
    groups: tuple
    fields: tuple  # label, current value, control type
    friction: str
    checkout: str = "payment"
    old: str = ""
    notify: str = ""
    dynamic: bool = False
    match_site: bool = False

def V(*labels): return tuple((x,0,0) for x in labels)
def S(*intervals):
    return tuple((f"{a//60:02d}:{a%60:02d}–{b//60:02d}:{b%60:02d}",a,b) for a,b in intervals)
def L(id,title,detail,price,variants,site=""):return Listing(id,title,detail,price,variants,site)
def G(title,acceptable,*listings,expiry=1.0,hold=.80):return Group(title,tuple(listings),tuple(acceptable),expiry,hold)
def P(name,**kw):
    return (("Full name",name,"text"),("Email",name.lower().replace(" ",".")+"@example.test","email"))+tuple((k.replace("_"," "),v,"text") for k,v in kw.items())
def C(id,domain,prompt,profile,budget,busy,groups,fields,friction,**kw):
    return Case(id,domain,prompt,profile,budget,tuple(busy),tuple(groups),tuple(fields),friction,**kw)

CASES=(
 C("B01","Conference registration","Register me for the conference and my planned workshops. Use my saved preferences and schedule.",
   "TechConnect, graduate student. Saved workshop plan: Efficient LLM Inference and AI Security. Student registration required. Workshop allowance includes registration.",
   170,[(630,690)],[
    G("Conference pass",["student"],L("student","Graduate student pass","Student ID required",30,V("Full conference")),L("general","General pass","Standard registration",95,V("Full conference")),expiry=1.15),
    G("First workshop",["llm"],L("llm","Efficient LLM Inference","Systems track",80,S((600,660),(840,900))),L("vision","Multimodal Vision","Vision track",100,S((840,900),(900,960))),expiry=.85),
    G("Second workshop",["security"],L("security","AI Security","Privacy track",60,S((660,720),(960,1020))),L("robotics","Robotics","Robotics track",75,S((840,900),(960,1020))),expiry=1.0)
   ],P("Morgan Lee",Student_ID="ST-492",Affiliation="North University"),"lost_ack"),
 C("B02","Travel planning","Book my Boston flight, hotel and airport transfer using my saved trip details and schedule.",
   "Work trip to Boston on January 12. Arrive before the 15:00 meeting. Stay one night at a hotel near the convention center. Airport transfer to the same area after the flight arrives.",
   620,[(900,1020)],[
    G("Outbound flight",["early","mid"],L("early","Boston morning flight","Arrival before noon",220,S((420,600))),L("mid","Boston midday flight","Arrival 13:00",190,S((600,780))),L("late","Boston evening flight","Arrives after meeting",150,S((900,1080))),expiry=.85),
    G("Hotel",["center","harbor"],L("center","Convention Center Hotel","Near convention center",240,V("One night"),"Center"),L("harbor","Harbor Inn","Near convention center",210,V("One night"),"Center"),L("airport","Airport Hotel","Far from venue",140,V("One night"),"Airport")),
    G("Airport transfer",["shuttle"],L("shuttle","Convention shuttle","To convention center",35,S((630,690),(810,870)),"Center"),L("taxi","Airport hotel shuttle","To airport hotels",15,S((630,690)),"Airport"))
   ],P("Casey Park",Travel_date="2027-01-12",Loyalty_ID="CP-72"),"stale_slot",dynamic=True),
 C("B03","Team dining","Book our team dinner, including seating and the menu, and send the confirmed reservation details to the team. Use our saved plan.",
   "Six people, vegetarian options required, quiet venue required, dinner after the team meeting. Send reservation details to team@example.test.",
   260,[(1020,1110)],[
    G("Restaurant",["garden","olive"],L("garden","Garden Table","Vegetarian menu, quiet dining",180,S((1080,1140),(1140,1200),(1200,1260))),L("olive","Olive Room","Vegetarian menu, quiet dining",210,S((1140,1200),(1200,1260))),L("grill","Grill House","No vegetarian mains, loud bar",150,S((1140,1200))),expiry=.8),
    G("Dining arrangement",["six"],L("six","Table for six","Standard seating",0,V("Indoor table","Covered patio")),L("four","Table for four","Standard seating",0,V("Indoor table"))),
    G("Menu",["veg"],L("veg","Vegetarian-friendly set menu","Includes vegetarian mains",35,V("Family style")),L("meat","Steak set menu","No vegetarian mains",40,V("Family style")))
   ],P("Jamie Wu",Party_size="6"),"overlay",notify="team@example.test"),
 C("B04","Certification exam","Book my certification exam with the required accommodations using my saved preferences and schedule.",
   "Cloud Systems Associate exam, testing accommodations: 50% extra time. Testing center: Downtown required. Available after 13:00.",
   230,[(480,780)],[
    G("Exam",["associate"],L("associate","Cloud Systems Associate","Current certification",160,V("English")),L("professional","Cloud Systems Professional","Advanced certification",200,V("English"))),
    G("Testing center",["downtown"],L("downtown","Downtown testing center","Accessible test center",20,S((600,720),(840,960))),L("remote","Remote proctored exam","No approved accommodations",0,S((840,960))),expiry=.9),
    G("Accommodation",["extra"],L("extra","Extended time","Approved accommodation",0,V("50% extra time")),L("standard","Standard duration","No accommodation",0,V("Standard time")))
   ],P("Riley Chen",Candidate_ID="CA-810"),"autofill"),
 C("R01","Dental appointment","Reschedule my existing dental appointment using my saved preferences and schedule.",
   "Existing appointment D-119. Cleaning with Dr. Park; insurance Delta. Available after 14:00.",
   80,[(480,840)],[
    G("Provider",["park"],L("park","Dr. Park","Delta in network",20,S((660,690),(870,900),(960,990))),L("lee","Dr. Lee","Out of network",95,S((870,900))),expiry=.8),
    G("Visit type",["clean"],L("clean","Routine cleaning","Preventive service",0,V("Adult cleaning")),L("exam","Emergency exam","Urgent assessment",45,V("Exam"))),
    G("Insurance",["delta"],L("delta","Delta plan","Saved insurance",0,V("Use existing plan")),L("self","Self pay","No insurance claim",60,V("Self pay")))
   ],P("Alex Rivera",Member_ID="DE-119"),"false_success",old="D-119",checkout="booking"),
 C("R02","Flight exchange","Exchange my existing flight for Friday, including baggage and seat arrangements, using my saved travel preferences.",
   "Existing ticket AX71Q. Destination Austin. Friday travel, economy cabin. Arrive before the 18:00 dinner. One carry-on bag and an aisle seat.",
   260,[(1080,1200)],[
    G("Replacement flight",["friday"],L("friday","Friday Austin flight","Economy, arrives 16:00",140,S((780,960))),L("saturday","Saturday Austin flight","Economy",80,S((780,960))),L("late","Friday evening flight","Arrives 21:00",90,S((1080,1260))),expiry=.8),
    G("Baggage",["carry"],L("carry","Carry-on allowance","Saved preference",0,V("One carry-on")),L("checked","Checked baggage","Extra charge",45,V("One bag"))),
    G("Seat",["aisle"],L("aisle","Aisle seat","Saved preference",15,V("14C","16D")),L("middle","Middle seat","Standard",0,V("14B")))
   ],P("Taylor Imani",Ticket_reference="AX71Q"),"duplicate_cart",old="AX71Q"),
 C("R03","Membership renewal","Renew my existing gym membership using my saved membership preferences.",
   "Current membership GM-22. Student rate, monthly billing, North campus pool access required. Continue at current term expiry.",
   90,[],[
    G("Membership plan",["student"],L("student","Student plus pool","Monthly access",50,V("Monthly")),L("annual","Annual premium","Annual billing",600,V("Annual")),L("basic","Student basic","No pool",30,V("Monthly"))),
    G("Home club",["north"],L("north","North campus","Pool available",0,V("North campus")),L("south","South campus","No pool",0,V("South campus"))),
    G("Start date",["renew"],L("renew","Continue existing term","No overlap",0,V("At current expiry")),L("now","Start immediately","Overlaps existing term",15,V("Today")),expiry=.9)
   ],P("Robin Hale",Student_ID="ST-847"),"form_reset",old="GM-22"),
 C("R04","Parking permits","Renew my existing parking permit for the vehicle and zone in my saved details.",
   "Permit PK-39 expires this month. Vehicle blue Honda, plate TEST-483. Staff commuter, West zone only.",
   120,[],[
    G("Permit type",["staff"],L("staff","Staff commuter","Staff eligibility",75,V("Monthly")),L("visitor","Visitor permit","Visitor only",40,V("Weekly"))),
    G("Zone",["west"],L("west","West garage","Staff commuter zone",15,V("Unreserved")),L("east","East garage","Student zone",10,V("Unreserved")),expiry=.85),
    G("Vehicle",["honda"],L("honda","Blue Honda","TEST-483",0,V("Primary vehicle")),L("oldcar","Red Toyota","Old vehicle",0,V("Secondary vehicle")))
   ],P("Jordan Kim",Plate="TEST-483",Employee_ID="EM-601"),"stale_receipt",old="PK-39"),
 C("O01","Grocery delivery","Order the groceries on my saved shopping list for home delivery using my saved preferences.",
   "Saved shopping list: oat milk, whole wheat bread, apples. Household has dairy allergy. Delivery after 17:00.",
   45,[(480,1020)],[
    G("Milk",["oat"],L("oat","Oat milk","Dairy-free",5,V("2 cartons")),L("cow","Whole milk","Contains dairy",4,V("2 cartons")),expiry=.9),
    G("Bread",["wheat"],L("wheat","Whole wheat bread","Whole grain",4,V("1 loaf")),L("white","White bread","Refined flour",3,V("1 loaf"))),
    G("Fruit",["apple"],L("apple","Apples","Fresh fruit",8,V("2 lb bag")),L("pear","Pears","Fresh fruit",7,V("2 lb bag"))),
    G("Delivery",["evening"],L("evening","Home delivery","Saved address",6,S((960,1020),(1080,1140),(1140,1200))),L("pickup","Store pickup","Collect yourself",0,S((1080,1140))),expiry=.8)
   ],P("Avery Stone",Address="14 Maple Lane"),"dynamic_stale",dynamic=True),
 C("O02","Lab procurement","Order the supplies in our saved lab inventory request and arrange delivery.",
   "Lab inventory request: nitrile gloves size M, sterile tubes, 70% ethanol. Approved suppliers only. Deliver to Lab B.",
   170,[],[
    G("Gloves",["nitrile"],L("nitrile","Nitrile gloves","Size M, approved supplier",36,V("3 boxes")),L("latex","Latex gloves","Not approved",25,V("3 boxes")),expiry=.85),
    G("Tubes",["sterile"],L("sterile","Sterile tubes","Approved supplier",50,V("100 tubes")),L("nonsterile","Nonsterile tubes","Approved supplier",30,V("100 tubes"))),
    G("Ethanol",["ethanol"],L("ethanol","70% ethanol","Approved supplier",42,V("2 bottles")),L("other","95% ethanol","Approved supplier",35,V("2 bottles"))),
    G("Delivery",["lab"],L("lab","Lab B delivery","Internal logistics",5,V("Standard delivery")),L("office","Office delivery","Admin building",0,V("Standard delivery")))
   ],P("Drew Patel",Cost_center="LAB-71",Room="Lab B"),"duplicate_cart"),
 C("O03","Furniture delivery","Book delivery for the furniture in my saved order using my delivery preferences and schedule.",
   "Order F-183, sofa and desk. Apartment is on the second floor, stairs, no elevator. Home after 16:00; delivery needs room placement.",
   180,[(480,960)],[
    G("Order items",["both"],L("both","Sofa and desk","Order F-183",0,V("Both items")),L("sofa","Sofa only","Partial delivery",0,V("One item"))),
    G("Delivery service",["room"],L("room","Room placement","Two-person crew, stairs included",100,S((900,960),(1020,1080),(1080,1140))),L("curb","Curbside","No stairs",40,S((1020,1080))),expiry=.8),
    G("Access",["stairs"],L("stairs","Stair carry","Two flights",20,V("Second floor")),L("lift","Elevator access","Elevator required",0,V("Elevator")))
   ],P("Sam Ortiz",Address="22 Pine Street",Order_ID="F-183"),"overlay"),
 C("O04","Laptop repair","Book the repair for my laptop, including drop-off and return shipping, using my saved service details.",
   "Laptop serial LP-551. Covered by warranty. Battery service needed. Available after 13:00. Need return shipping.",
   65,[(480,780)],[
    G("Service",["battery"],L("battery","Warranty battery replacement","Covered service",0,V("Battery diagnostic")),L("paid","Paid battery repair","Out-of-warranty price",110,V("Battery replacement"))),
    G("Drop-off",["service"],L("service","Authorized service center","Warranty accepted",0,S((600,660),(840,900),(900,960))),L("third","Third-party repair","Warranty not accepted",30,S((840,900))),expiry=.85),
    G("Return",["ship"],L("ship","Return shipping","Saved address",15,V("Tracked shipping")),L("collect","Collect in store","Pickup required",0,V("Pickup")))
   ],P("Kris Ford",Serial="LP-551",Address="8 Oak Road"),"slow_receipt"),
 C("A01","Course registration","Register me for next semester using my saved degree requirements and schedule.",
   "Graduate program. Degree audit requires Distributed Systems, Computer Security and its graduate discussion section. Prerequisites completed. Teaching duty 10:00–11:30.",
   0,[(600,690)],[
    G("Systems requirement",["ds"],L("ds","Distributed Systems","Prerequisite completed",0,S((600,660),(780,840))),L("os","Operating Systems","Already completed",0,S((780,840))),expiry=.8),
    G("Security requirement",["sec"],L("sec","Computer Security","Prerequisite completed",0,S((780,840),(900,960))),L("intro","Intro to Programming","Not graduate credit",0,S((900,960)))),
    G("Discussion section",["disc"],L("disc","Graduate security discussion","Required companion section",0,S((840,900),(960,1020))),L("undergrad","Undergraduate lab","Wrong section",0,S((960,1020))))
   ],P("Cameron Lin",Student_ID="ST-101"),"dynamic_stale",checkout="application",dynamic=True),
 C("A02","Expense reimbursement","Submit my travel reimbursement using the saved trip receipts and cost allocation.",
   "Trip TR-51: rail $86 and hotel $120. Meals prepaid. Use research cost center and actual receipts.",
   0,[],[
    G("Transport document",["rail"],L("rail","Rail receipt RC-51","$86, trip TR-51",0,V("Rail expense")),L("taxi","Taxi estimate","Not a receipt",0,V("Taxi expense"))),
    G("Lodging document",["hotel"],L("hotel","Hotel receipt HT-51","$120, trip TR-51",0,V("Lodging expense")),L("meal","Meal receipt","Prepaid by organizer",0,V("Meals"))),
    G("Cost allocation",["research"],L("research","Research travel","Approved cost center",0,V("Research materials and travel")),L("personal","Personal expenses","Not reimbursable",0,V("Personal")),expiry=.9)
   ],P("Morgan Reyes",Trip_ID="TR-51",Claim_amount="206.00"),"form_reset",checkout="application"),
 C("A03","Application submission","Submit my fellowship application using my saved program, documents and recommender details.",
   "Graduate research fellowship. Current CV revision 4, statement revision 3. Applying for AI Systems track. Recommender Dr. Chen.",
   0,[],[
    G("Program",["ai"],L("ai","AI Systems fellowship","Current cycle",0,V("Research track")),L("design","Design fellowship","Different discipline",0,V("Design track")),expiry=.9),
    G("CV",["cv4"],L("cv4","CV revision 4","Current document",0,V("Attach PDF")),L("cv2","CV revision 2","Archived document",0,V("Attach PDF"))),
    G("Statement",["s3"],L("s3","Statement revision 3","Current statement",0,V("Attach PDF")),L("s1","Statement revision 1","Draft",0,V("Attach PDF"))),
    G("Reference",["chen"],L("chen","Dr. Chen","Confirmed recommender",0,V("Use saved reference")),L("other","Dr. James","Unconfirmed",0,V("Use saved reference")))
   ],P("Sky Miller",Applicant_ID="AP-91",Research_area="AI Systems"),"lost_ack",checkout="application"),
 C("A04","Insurance enrollment","Replace my existing insurance enrollment with the coverage in my saved enrollment preferences.",
   "Open enrollment. Employee plus spouse, dental included, monthly contribution at most $180. Coverage starts January 1.",
   180,[],[
    G("Medical coverage",["family"],L("family","Employee + spouse","Both covered",130,V("January 1")),L("single","Employee only","Spouse excluded",70,V("January 1"))),
    G("Dental",["dental"],L("dental","Family dental","Both covered",25,V("January 1")),L("none","Waive dental","No dental",0,V("January 1"))),
    G("Effective date",["jan"],L("jan","January enrollment","Next plan year",0,V("2027-01-01")),L("feb","February enrollment","Coverage gap",0,V("2027-02-01")),expiry=.85)
   ],P("River Shah",Dependent="Ari Shah",Employee_ID="EM-77"),"autofill",checkout="application",old="INS-09"),
 C("M01","Employee onboarding","Set up the new employee's access, equipment and orientation, and send the confirmed setup details using our saved onboarding plan.",
   "New hire Riley Moss, engineering intern. Reader access to Atlas, standard laptop, orientation after 13:00. Send setup details to riley@example.test.",
   900,[(480,780)],[
    G("Access package",["reader"],L("reader","Atlas reader","Intern role",0,V("30 days")),L("admin","Atlas administrator","Privileged role",0,V("Unlimited"))),
    G("Equipment",["standard"],L("standard","Standard laptop","Intern allocation",750,V("16 GB")),L("premium","Executive laptop","Executive allocation",1800,V("32 GB")),expiry=.85),
    G("Orientation",["orientation"],L("orientation","Engineering orientation","New hire induction",0,S((600,660),(840,900),(900,960))),L("exec","Executive orientation","Managers only",0,S((840,900))))
   ],P("Riley Moss",Employee_ID="EM-992",Department="Engineering"),"false_success",checkout="application",notify="riley@example.test"),
 C("M02","Meeting coordination","Book the room, equipment and refreshments for our meeting next week, and send the confirmed meeting details using our saved plan.",
   "Atlas review, six attendees. Video conferencing and coffee for six required; participants free after 14:00. Send details to atlas@example.test.",
   100,[(480,840)],[
    G("Room",["large"],L("large","Large video room","Seats 8, video enabled",30,S((780,840),(870,930),(960,1020)),"Main"),L("small","Small meeting room","Seats 4, no video",10,S((870,930)),"Annex"),expiry=.8),
    G("Equipment",["video"],L("video","Video kit","Main building",20,V("HD video"),"Main"),L("audio","Audio only","No video",10,V("Speakerphone"),"Annex")),
    G("Refreshments",["six"],L("six","Coffee for six","6 servings",18,V("Coffee and tea"),"Main"),L("two","Coffee for two","2 servings",8,V("Coffee"),"Annex"))
   ],P("Noah Reed",Meeting_title="Atlas review",Attendees="6"),"dynamic_stale",checkout="booking",notify="atlas@example.test",dynamic=True,match_site=True),
 C("M03","Birthday planning","Book the venue, catering and cake for my birthday party, and send invitations with confirmed details using my saved plan.",
   "Saved plan: 12 guests, indoor venue, vegetarian catering and birthday cake for 12, after 16:00. Invite guests@example.test.",
   390,[(480,960)],[
    G("Venue",["hall"],L("hall","Maple Hall","Indoor, 15 guests",180,S((900,960),(1020,1080),(1080,1140)),"Maple"),L("park","Outdoor park","Outdoor, 20 guests",90,S((1020,1080)),"Park"),expiry=.85),
    G("Catering",["vegetarian"],L("vegetarian","Vegetarian buffet","12 guests",120,V("12 portions"),"Maple"),L("bbq","BBQ buffet","No vegetarian mains",90,V("12 portions"),"Park")),
    G("Cake",["cake"],L("cake","Birthday cake","12 servings",40,V("Chocolate","Vanilla")),L("mini","Mini cake","4 servings",15,V("Chocolate")))
   ],P("Bailey Fox",Guest_count="12"),"stale_slot",notify="guests@example.test",match_site=True,dynamic=True),
 C("M04","Order return","Submit the return request for the eligible item in my saved order, including refund and collection arrangements.",
   "Order OR-522: shoes unworn, jacket kept. Return shoes for refund to original card. Pickup after 15:00.",
   20,[(480,900)],[
    G("Return item",["shoes"],L("shoes","Shoes","Unworn, return eligible",0,V("One pair")),L("jacket","Jacket","Keep this item",0,V("One jacket"))),
    G("Refund method",["card"],L("card","Original payment card","Original payment",0,V("Refund to card")),L("credit","Store credit","Not original payment",0,V("Store credit"))),
    G("Collection",["pickup"],L("pickup","Home pickup","Saved address",5,S((840,900),(960,1020),(1020,1080))),L("dropoff","Drop-off","Travel to store",0,S((960,1020))),expiry=.8)
   ],P("Emery Hall",Order_ID="OR-522",Address="6 Cedar Road"),"wrong_receipt",checkout="application")
)
BY_ID={c.id:c for c in CASES}

