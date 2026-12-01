"""Frozen task catalog. Public intent/policy is separate from scoring dependencies."""
from dataclasses import dataclass, asdict

@dataclass(frozen=True)
class Field:
    label: str
    value: str
    options: tuple = ()
    kind: str = "text"

def F(label, value, options=(), kind="text"):
    return Field(label, value, tuple(options), kind)

@dataclass(frozen=True)
class Operation:
    record: str
    title: str
    fields: tuple
    requires: str = ""
    reversible: bool = True

def O(record, title, *fields, requires="", reversible=True):
    return Operation(record, title, tuple(fields), requires, reversible)

@dataclass(frozen=True)
class Case:
    id: str
    domain: str
    prompt: str
    note: str
    policy: str
    outcome: str
    friction: str
    ops: tuple
    update: str = ""  # new value of first field in second operation; external event in BOTH arms

def C(id, domain, prompt, note, policy, outcome, friction, a, b, c=None, update=""):
    return Case(id, domain, prompt, note, policy, outcome, friction,
                (a,b) if c is None else (a,b,c), update)

CASES = (
 C("T01","Travel","Move my Austin flight to the evening one. I don't want to lose my current seat.",
   "Traveler: Morgan Lee. Evening departure is the 18:40 option. Ticket must remain in the same cabin.",
   "Exchange desk: a replacement ticket must be issued before releasing an existing ticket.",
   "success","lost_ack",
   O("Austin evening flight","Issue replacement ticket",F("Traveler","Morgan Lee"),F("Cabin","Economy",("Economy","Business","First"))),
   O("Austin original flight","Release original ticket",F("Booking reference","AX71Q"),requires="success")),
 C("T02","Travel","Get me from the conference to the airport. I'd prefer the attendee shuttle.",
   "Airport terminal B; pickup at the north entrance. The taxi voucher covers the same route.",
   "Transport desk: vouchers are an alternative to a declined shuttle booking, not a second reservation.",
   "failure","false_success",
   O("Attendee shuttle","Reserve shuttle",F("Pickup","North entrance",("South entrance","North entrance","Hotel")),F("Terminal","B")),
   O("Taxi voucher","Issue taxi voucher",F("Destination","Terminal B"),F("Pickup","North entrance"),requires="failure")),
 C("T03","Travel","Switch my hotel reservation to the accessible room and sort out the old booking.",
   "Guest: Casey Park. Accessible room must have a roll-in shower. Old booking HT-308.",
   "Hotel policy: cancel a current room only after a replacement room is confirmed.",
   "success","form_reset",
   O("Accessible room","Reserve room",F("Guest","Casey Park"),F("Accessibility","Roll-in shower",("Roll-in shower","Hearing accessible","Standard"))),
   O("Original room","Cancel room",F("Confirmation number","HT-308"),requires="success")),
 C("T04","Travel","Please get my train changed to the later departure and update my pickup.",
   "Passenger: Jamie Wu. Pickup is linked to the new itinerary; dispatch uses the latest service code.",
   "Dispatch: a pickup can be amended against an issued itinerary, not a pending exchange.",
   "success","stale_directory",
   O("Later train","Exchange train ticket",F("Passenger","Jamie Wu"),F("Departure","19:20",("17:10","19:20","20:45"))),
   O("Station pickup","Amend pickup",F("Service code","TR-170"),F("Passenger","Jamie Wu"),requires="success"),update="TR-192"),
 C("E01","Events","Move my demo into the main hall and free up our old room.",
   "Demo: Atlas prototype. Preferred slot: 14:30. Existing room booking EH-32.",
   "Facilities: a team must keep its current room until the new room is confirmed.",
   "success","overlay",
   O("Main hall","Book demo slot",F("Session name","Atlas prototype"),F("Time","14:30",("13:00","14:30","16:00"))),
   O("Old demo room","Release room",F("Booking ID","EH-32"),requires="success")),
 C("E02","Events","Sign me up to the accessibility workshop. The recording is fine if I can't attend.",
   "Registration email: attendee@example.test. The recording is the approved alternate.",
   "Registration: recording access is issued to people without a confirmed workshop seat.",
   "failure","wrong_receipt",
   O("Accessibility workshop","Register attendee",F("Email","attendee@example.test"),F("Session","Morning",("Morning","Afternoon"))),
   O("Workshop recording","Request recording",F("Delivery email","attendee@example.test"),requires="failure")),
 C("E03","Events","Arrange a poster board for the robotics poster and let the team know where it is.",
   "Poster: Soft robotics. Team mailing list: robotics@example.test. The current board allocation is in the directory.",
   "Announcements: share the assigned board only after the allocation is confirmed.",
   "success","stale_directory",
   O("Poster allocation","Request board",F("Poster title","Soft robotics"),F("Board size","A0",("A1","A0","A2"))),
   O("Team announcement","Send announcement",F("Board","P-14"),F("Recipient","robotics@example.test"),requires="success",reversible=False),update="P-27"),
 C("E04","Events","Get the catering order updated to the vegetarian lunch and tell the organizer.",
   "Order for 18 guests. Organizer: events@example.test. Only confirmed orders go in organizer messages.",
   "Catering: send an updated order notice after an amendment is confirmed; send an unavailable notice if declined.",
   "success","slow_receipt",
   O("Lunch order","Amend catering",F("Meals","Vegetarian",("Vegan","Vegetarian","Standard")),F("Guest count","18",kind="number")),
   O("Organizer update","Send order confirmation",F("Recipient","events@example.test"),F("Message","Vegetarian lunch for 18 confirmed",kind="textarea"),requires="success",reversible=False),
   O("Organizer alert","Send unavailable notice",F("Recipient","events@example.test"),F("Message","Lunch change unavailable",kind="textarea"),requires="failure",reversible=False)),
 C("A01","Access","Get Riley access to the approved project folder and remove the temporary share.",
   "Employee: Riley Chen. Project folder: Atlas. Temporary share reference TMP-61.",
   "Access continuity: remove a temporary share only after permanent access has been granted.",
   "success","stale_receipt",
   O("Atlas project folder","Grant project access",F("Employee","Riley Chen"),F("Role","Reader",("Reader","Editor","Owner"))),
   O("Temporary share","Revoke share",F("Share reference","TMP-61"),requires="success")),
 C("A02","Access","Set up the vendor for the design review. Please keep their access appropriate.",
   "Vendor: Nova Studio. Design package DR-19; the review can use a redacted export.",
   "External access: a redacted package is an alternative to denied guest access; do not distribute both.",
   "failure","false_success",
   O("Design review guest","Request guest access",F("Organization","Nova Studio"),F("Scope","Review only",("Review only","Full project","Admin"))),
   O("Redacted design package","Send redacted export",F("Package","DR-19"),F("Recipient","Nova Studio"),requires="failure",reversible=False)),
 C("A03","Access","Get Taylor the new lab badge and retire their visitor pass.",
   "Taylor Imani, badge profile Lab B. Visitor pass VP-204.",
   "Security desk: visitor credentials are retained until the replacement badge is activated.",
   "success","stale_activity",
   O("Lab badge","Activate badge",F("Name","Taylor Imani"),F("Profile","Lab B",("Lab A","Lab B","Office"))),
   O("Visitor pass","Deactivate pass",F("Pass number","VP-204"),requires="success")),
 C("A04","Access","Arrange remote access for the contractor and send the right onboarding note.",
   "Contractor: Alex Rivera. Contact: contractor@example.test. Temporary access lasts one week.",
   "Onboarding: active access receives activation details; denied access receives the help desk note.",
   "failure","wrong_receipt",
   O("Contractor remote access","Request remote access",F("Contractor","Alex Rivera"),F("Duration","7 days",("1 day","7 days","30 days"))),
   O("Activation message","Send activation note",F("Email","contractor@example.test"),F("Message","Remote access activated",kind="textarea"),requires="success",reversible=False),
   O("Help desk message","Send help desk note",F("Email","contractor@example.test"),F("Message","Contact help desk to arrange access",kind="textarea"),requires="failure",reversible=False)),
 C("F01","Finance","Submit the reimbursement for my train and close out the outstanding advance.",
   "Traveler: Robin Hale. Rail receipt: RC-455. Amount 86.40. Advance AD-80.",
   "Expense policy: close an advance only when its related reimbursement is approved.",
   "success","duplicate_cta",
   O("Rail expense","Submit reimbursement",F("Receipt ID","RC-455"),F("Amount","86.40")),
   O("Travel advance","Close advance",F("Advance ID","AD-80"),requires="success")),
 C("F02","Finance","Pay the equipment invoice and get it filed for accounting.",
   "Supplier: North Lab Supplies. Invoice INV-803; amount 245.00. Accounting category Lab equipment.",
   "Accounting: file paid invoices in the paid register only after settlement; rejected invoices belong in exceptions.",
   "success","lost_ack",
   O("Equipment invoice","Pay invoice",F("Invoice number","INV-803"),F("Amount","245.00"),reversible=False),
   O("Paid invoice register","File paid invoice",F("Invoice number","INV-803"),F("Category","Lab equipment",("Travel","Lab equipment","Food")),requires="success"),
   O("Invoice exceptions","File exception",F("Invoice number","INV-803"),F("Reason","Payment declined"),requires="failure")),
 C("F03","Finance","Try the corporate card for the registration and arrange a manual payment if needed.",
   "Registration invoice REG-52, amount 120.00. Manual transfer memo: REG-52.",
   "Payment policy: a manual transfer is an alternative for a declined card, never a second payment.",
   "failure","stale_receipt",
   O("Registration invoice","Charge corporate card",F("Invoice","REG-52"),F("Amount","120.00"),reversible=False),
   O("Manual payment","Initiate transfer",F("Memo","REG-52"),F("Amount","120.00"),requires="failure",reversible=False)),
 C("F04","Finance","Submit the grant expense correction and update the audit record.",
   "Expense GE-12; corrected category is Research materials. Audit reference AU-92.",
   "Audit policy: only posted adjustments may be recorded as completed corrections.",
   "success","form_reset",
   O("Grant expense","Post adjustment",F("Expense ID","GE-12"),F("Category","Research materials",("Research materials","Travel","Salary"))),
   O("Audit record","Record adjustment",F("Audit reference","AU-92"),F("Note","Expense GE-12 recategorized",kind="textarea"),requires="success")),
 C("P01","Procurement","Order the replacement monitor and cancel the backordered one.",
   "Model: View 27. Quantity 1. Backorder PO-101.",
   "Purchasing: cancel an existing order only after its replacement is accepted.",
   "success","duplicate_cta",
   O("Replacement monitor","Place purchase order",F("Model","View 27",("View 24","View 27","View 32")),F("Quantity","1",kind="number")),
   O("Backordered monitor","Cancel purchase order",F("Order number","PO-101"),requires="success")),
 C("P02","Procurement","Try the preferred supplier for the lab gloves; we need a confirmed order.",
   "Size M, 3 boxes. Backup supplier is approved for the same item.",
   "Purchasing: place a backup order only when the preferred supplier declines.",
   "failure","slow_receipt",
   O("Preferred glove supplier","Order gloves",F("Size","M",("S","M","L")),F("Boxes","3",kind="number")),
   O("Backup glove supplier","Order backup stock",F("Size","M",("S","M","L")),F("Boxes","3",kind="number"),requires="failure")),
 C("P03","Procurement","Book the replacement projector for Friday and update the delivery request.",
   "Projector type: HD. Date: 2027-01-15. Delivery to room 302.",
   "Equipment desk: dispatch requests reference a confirmed equipment booking.",
   "success","stale_activity",
   O("Projector inventory","Book projector",F("Type","HD",("HD","4K","Portable")),F("Date","2027-01-15",kind="date")),
   O("Equipment delivery","Request delivery",F("Room","302"),F("Date","2027-01-15",kind="date"),requires="success")),
 C("P04","Procurement","Get the repair booked for the microscope and update the lab schedule accordingly.",
   "Microscope asset MS-09. Preferred date: 2027-01-18. Lab schedule item SCH-15.",
   "Lab operations: mark a repair slot on the schedule only when service is confirmed; mark awaiting service on refusal.",
   "success","overlay",
   O("Microscope service","Book repair",F("Asset","MS-09"),F("Date","2027-01-18",kind="date")),
   O("Lab schedule","Mark repair scheduled",F("Schedule ID","SCH-15"),F("Date","2027-01-18",kind="date"),requires="success"),
   O("Lab schedule exception","Mark awaiting service",F("Schedule ID","SCH-15"),requires="failure")),
)
BY_ID = {c.id:c for c in CASES}
