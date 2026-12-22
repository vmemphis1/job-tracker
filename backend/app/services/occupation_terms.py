"""The names Australian employers use for the same job, grouped by profession.

These complement the official ABS titles in osca.json with the words found in job ads. Each line reads

    names for one job : kinds of that job > related jobs

A search for any of the first names finds all of them and every kind. A search for one kind finds only that
kind. Related jobs are added when "Include related job titles" is on. The heading is the job's category.
Plurals, spelling, word order and short forms such as RN or HR are handled by job_titles.py.
"""

JOBS = """
[Nursing]
Nurse
Registered Nurse, Staff Nurse: Clinical Nurse, Theatre Nurse, Scrub Nurse, Scout Nurse, Perioperative Nurse, Emergency Nurse, ICU Nurse, Critical Care Nurse, Community Nurse, Practice Nurse, Mental Health Nurse, School Nurse, Ward Nurse, Nurse Midwife > Nurse Practitioner, Nurse Educator, Nurse Consultant, Nurse Unit Manager, Midwife
Enrolled Nurse, Endorsed Enrolled Nurse > Registered Nurse, Assistant in Nursing
Assistant in Nursing, Nursing Assistant, Nurse Assistant, Undergraduate Nurse > Personal Care Assistant, Enrolled Nurse
Midwife, Registered Midwife: Clinical Midwife > Registered Nurse
Nurse Unit Manager, Nurse Manager, Nursing Unit Manager

[Healthcare]
Doctor, Medical Practitioner, Medical Officer, Physician: General Practitioner, Resident Medical Officer, Hospital Medical Officer, Junior Medical Officer, Medical Registrar, Surgeon, Anaesthetist, Psychiatrist, Paediatrician > Medical Intern
General Practitioner, Family Doctor > Medical Officer
Dentist, Dental Practitioner, Dental Surgeon > Oral Health Therapist, Orthodontist
Dental Assistant, Dental Nurse > Dental Receptionist, Oral Health Therapist
Oral Health Therapist, Dental Hygienist, Dental Therapist
Pharmacist > Pharmacy Assistant, Pharmacy Technician
Pharmacy Assistant, Pharmacy Technician, Dispensary Technician, Dispensary Assistant, Pharmacy Retail Assistant > Retail Assistant
Physiotherapist, Physical Therapist > Exercise Physiologist, Allied Health Assistant
Occupational Therapist > Allied Health Assistant
Speech Pathologist, Speech Therapist, Speech Language Pathologist, Speech and Language Therapist
Psychologist > Counsellor, Behaviour Support Practitioner
Behaviour Support Practitioner, Behaviour Support Specialist > Psychologist
Dietitian > Nutritionist
Exercise Physiologist > Physiotherapist, Allied Health Assistant
Allied Health Assistant, Therapy Assistant, Physiotherapy Assistant, Occupational Therapy Assistant, Speech Therapy Assistant
Podiatrist
Chiropractor
Osteopath
Optometrist > Optical Dispenser
Optical Dispenser, Optical Assistant
Audiologist, Audiometrist
Radiographer, Medical Imaging Technologist, Medical Radiation Practitioner, Radiologic Technologist > Sonographer, Radiation Therapist
Sonographer, Ultrasonographer
Pathology Collector, Phlebotomist, Blood Collector, Specimen Collector
Medical Scientist, Medical Laboratory Scientist, Hospital Scientist, Pathology Scientist > Laboratory Technician
Paramedic, Ambulance Officer > Patient Transport Officer
Wardsperson, Orderly, Hospital Orderly, Patient Services Assistant, Patient Support Assistant, Patient Care Assistant, Patient Transport Officer
Veterinarian, Veterinary Surgeon
Veterinary Nurse, Veterinary Assistant, Veterinary Technician > Animal Attendant
Massage Therapist, Remedial Massage Therapist, Remedial Therapist > Myotherapist
Sterilisation Technician, Sterilising Technician, CSSD Technician
Clinical Research Associate, Clinical Research Coordinator, Clinical Trials Coordinator, Clinical Trial Associate, Study Coordinator, Clinical Trials Assistant > Research Nurse, Research Assistant

[Community & Care]
Aged Care Worker, Aged Care Assistant, Personal Care Assistant, Personal Care Worker, Personal Carer, Carer, Caregiver, Care Worker, Care Assistant: Aged Care Support Worker, Residential Aged Care Worker, Residential Care Worker, Home Care Worker, Home Support Worker, Community Care Worker, Care Companion, Care Support Worker, Care Service Employee, In Home Carer, Assistant in Nursing, Nursing Assistant > Disability Support Worker, Lifestyle Coordinator, Enrolled Nurse
Disability Support Worker, Support Worker, Disability Worker, Disability Carer, Disability Care Worker > Aged Care Worker, Support Coordinator, Youth Worker
Childcare Worker, Childcare Educator, Childcare Assistant, Early Childhood Educator, Early Learning Educator, Early Years Educator: Early Childhood Assistant, Early Childhood Trainee, Childcare Trainee, Kindergarten Educator, Kindergarten Assistant, Outside School Hours Care, Certificate III Educator, Cert III Educator, Cert 3 Educator, Diploma Educator, Diploma Qualified Educator, Qualified Educator, Trainee Educator, Lead Educator, Assistant Educator, Room Leader > Early Childhood Teacher, Nanny, Teacher Aide
Nanny, Babysitter, Au Pair
Youth Worker, Youth Support Worker, Youth Officer, Youth Care Worker > Case Manager, Disability Support Worker
Case Manager, Case Worker > Support Coordinator, Social Worker, Youth Worker
Social Worker > Case Manager, Counsellor, Child Protection Practitioner
Counsellor > Psychotherapist, Social Worker
Child Protection Practitioner, Child Protection Officer, Child Protection Worker, Child Safety Officer, Child Protection Case Worker > Case Manager, Social Worker
Support Coordinator, NDIS Support Coordinator, Coordinator of Supports > Case Manager
Lifestyle Coordinator, Lifestyle Officer, Lifestyle Assistant, Diversional Therapist, Activities Coordinator, Activities Officer, Recreation Officer
Community Support Worker, Community Worker, Community Services Worker, Welfare Worker, Outreach Worker, Family Support Worker, Family Services Worker, Peer Support Worker, Mental Health Support Worker > Case Manager, Youth Worker
Community Development Officer, Community Engagement Officer, Community Services Officer, Community Programs Officer

[Education]
Teacher, School Teacher, Classroom Teacher > Teacher Aide, Tutor
Primary Teacher, Primary School Teacher, Primary Classroom Teacher, Elementary Teacher, Elementary School Teacher > Early Childhood Teacher
Secondary Teacher, Secondary School Teacher, High School Teacher: Mathematics Teacher, Science Teacher, Physics Teacher, Chemistry Teacher, Biology Teacher, History Teacher, Geography Teacher, Humanities Teacher
Early Childhood Teacher, Kindergarten Teacher, Preschool Teacher, Pre-primary Teacher > Early Childhood Educator
Special Education Teacher, Special Needs Teacher, Learning Support Teacher, Inclusion Teacher > Teacher Aide
Teacher Aide, Teacher Assistant, Teaching Assistant, Education Assistant, Integration Aide, Learning Support Officer, School Learning Support Officer, Learning Support Assistant, Classroom Assistant, Inclusion Support Assistant, Education Support Officer, Education Support Worker, Learning Assistant > Childcare Worker, Tutor
Tutor, Academic Tutor, Private Tutor > Teacher Aide
Lecturer, University Lecturer, Teaching Fellow > University Tutor, Teaching Associate, Research Fellow, Professor
Trainer and Assessor, Vocational Trainer, Vocational Teacher, TAFE Teacher, Workplace Trainer
Librarian > Library Officer, Library Technician
Library Officer, Library Assistant, Library Technician
School Principal, Assistant Principal, Deputy Principal, Head Teacher, Head of School

[Trades]
Electrician, Electrical Fitter, Electrical Mechanic, Electrical Tradesperson: Electrical Apprentice, Apprentice Electrical > Electrical Technician, Solar Installer
Carpenter, Joiner: Formworker, Carpentry Apprentice, Apprentice Carpentry > Cabinetmaker, Shopfitter
Cabinetmaker, Joiner > Carpenter
Plumber, Gasfitter: Drainer, Drainlayer, Plumbing Apprentice, Apprentice Plumbing > Roof Plumber
Mechanic, Motor Mechanic, Automotive Technician, Automotive Mechanic, Auto Technician, Vehicle Technician, Motor Vehicle Technician: Light Vehicle Technician, Heavy Vehicle Technician, Diesel Technician, Diesel Fitter, Automotive Apprentice, Workshop Technician > Automotive Electrician, Diesel Fitter, Tyre Fitter
Diesel Mechanic, Diesel Fitter, Heavy Diesel Fitter, Heavy Diesel Mechanic, Diesel Technician: Heavy Vehicle Mechanic, Heavy Vehicle Technician, Truck Mechanic, Plant Mechanic, Heavy Plant Mechanic, Heavy Equipment Mechanic, Heavy Equipment Technician, Plant Fitter, Mobile Plant Fitter > Mechanic, Mechanical Fitter
Fitter and Turner, Mechanical Fitter, Fitter, Fitter Machinist, Turner and Fitter: Maintenance Fitter, Plant Fitter, Fitting and Turning Apprentice > Machinist, Maintenance Technician
Machinist, CNC Machinist, Metal Machinist, CNC Operator > Fitter and Turner
Boilermaker, Welder, Welder Fabricator, Metal Fabricator, Boilermaker Welder, Fabricator Welder, Structural Steel Fabricator: Fabrication Apprentice > Sheetmetal Worker
Sheetmetal Worker, Sheetmetal Fabricator, Sheetmetal Tradesperson > Boilermaker
HVAC Technician, Refrigeration Mechanic, Refrigeration Technician, Air Conditioning Technician, Air Conditioning Mechanic, Refrigeration and Air Conditioning Mechanic, HVAC Mechanic, HVAC Installer, Air Conditioning Installer
Automotive Electrician, Auto Electrician > Mechanic, Electrician
Panelbeater, Panel Technician, Collision Repairer > Spray Painter
Spray Painter, Automotive Painter, Vehicle Painter > Panelbeater
Maintenance Technician, Maintenance Officer, Maintenance Worker, Maintenance Person, Handyperson, Maintenance Assistant, Property Maintenance Officer, Facilities Maintenance Officer > Mechanical Fitter, Electrician
Lift Mechanic, Lift Technician, Elevator Technician, Lift Electrician
Fire Technician, Fire Protection Technician, Dry Fire Technician, Sprinkler Fitter
Telecommunications Technician, Telecommunication Technician, NBN Technician, Cabler, Data Cabler, Fibre Technician
Lineworker, Powerline Worker, Distribution Lineworker
Solar Installer, Solar Technician, Solar Panel Installer > Electrician
Field Service Technician, Field Technician, Service Technician, Field Service Engineer, Service Engineer
Gardener, Groundsperson, Grounds Keeper, Greenkeeper, Horticulturist, Horticulturalist, Landscape Gardener, Landscaper: Garden Maintenance, Grounds Maintenance, Turf Maintenance, Horticulture Apprentice
Landscaper, Landscape Gardener, Landscape Labourer > Gardener
Arborist, Tree Climber, Tree Lopper
Locksmith
Butcher, Meat Cutter > Meat Worker
Baker, Bread Baker > Pastry Chef

[Construction]
Labourer, General Labourer: Construction Labourer, Builder's Labourer, Construction Worker, Trades Assistant, Site Labourer, General Hand, Yard Hand, Yardperson > Concreter, Traffic Controller
Construction Labourer, Builder's Labourer, Construction Worker, Site Labourer, Skilled Labourer > Labourer, Trades Assistant
Trades Assistant, Trade Assistant > Labourer
Builder, Licensed Builder, Home Builder > Carpenter, Site Supervisor
Bricklayer
Concreter, Concrete Finisher, Concrete Labourer
Plasterer, Gyprocker, Drywaller, Plasterboard Fixer
Painter, House Painter, Painter and Decorator > Decorator
Tiler, Wall and Floor Tiler
Roofer, Roof Tiler, Roof Plumber
Floor Layer, Flooring Installer, Carpet Layer, Vinyl Layer
Glazier, Glass Installer
Scaffolder > Rigger
Rigger, Dogger, Rigger Dogger > Scaffolder, Crane Operator
Crane Operator, Crane Driver, Tower Crane Operator
Plant Operator, Mobile Plant Operator, Machinery Operator, Heavy Machinery Operator: Excavator Operator, Loader Operator, Grader Operator, Dozer Operator, Roller Operator, Dump Truck Operator, Haul Truck Operator, Earthmoving Operator
Traffic Controller > Labourer
Site Supervisor, Construction Supervisor, Site Foreperson, Building Supervisor, Construction Foreperson > Site Manager
Foreperson: Site Foreperson > Site Supervisor
Construction Manager, Site Manager, Construction Project Manager > Site Supervisor
Estimator, Construction Estimator, Cost Estimator > Quantity Surveyor
Quantity Surveyor, Cost Planner, Cost Manager > Estimator
Building Surveyor, Building Certifier, Building Inspector
Contracts Administrator, Contract Administrator, Contracts Officer, Contracts Coordinator, Contracts Manager > Project Coordinator

[Transport & Logistics]
Truck Driver, Heavy Vehicle Driver, Heavy Rigid Driver, Heavy Combination Driver, Multi Combination Driver, Medium Rigid Driver: Linehaul Driver, Semi Trailer Driver, Tipper Driver, Tanker Driver, Road Train Driver, Road Train Operator > Delivery Driver
Delivery Driver, Courier, Courier Driver, Van Driver, Parcel Driver, Parcel Delivery: Food Delivery > Truck Driver
Bus Driver, Coach Driver, Bus Operator
Taxi Driver, Rideshare Driver, Chauffeur
Train Driver, Locomotive Driver, Tram Driver
Driver: Courier
Forklift Driver, Forklift Operator, Reach Truck Operator, Reach Truck Driver, High Reach Operator: Forklift > Storeperson
Storeperson, Warehouse Assistant, Warehouse Operator, Warehouse Worker, Warehouse Officer, Warehouse Team Member, Warehouse Associate, Pick Packer, Order Picker, Stores Officer: Warehouse Labourer, Warehouse Support, Warehouse All Rounder, Warehouse Attendant, Warehouse Hand, Distribution Centre Team Member, Stores Assistant, Storeperson Driver, Packer > Forklift Driver, Logistics Officer, Inventory Officer
Logistics Coordinator, Logistics Officer, Logistics Administrator, Freight Coordinator, Transport Coordinator, Shipping Coordinator, Transport Officer: Logistics Assistant > Supply Chain Coordinator, Transport Allocator
Transport Allocator, Fleet Allocator, Fleet Controller, Transport Scheduler, Dispatcher
Supply Chain Coordinator, Supply Chain Officer, Supply Chain Analyst, Supply Planner, Demand Planner, Inventory Planner > Logistics Coordinator
Inventory Officer, Inventory Controller, Stock Controller, Inventory Coordinator, Inventory Assistant > Storeperson
Flight Attendant, Cabin Crew
Pilot, First Officer, Aeroplane Pilot
Aircraft Maintenance Engineer, Aircraft Engineer, Licensed Aircraft Maintenance Engineer, Aircraft Mechanic
Baggage Handler, Ramp Agent, Airport Ground Crew, Ramp Service

[Hospitality]
Chef: Chef de Partie, Commis, Kitchen Apprentice > Cook, Kitchenhand
Cook: Breakfast Cook, Short Order Cook > Chef, Kitchenhand
Kitchenhand, Kitchen Assistant, Kitchen Steward, Dishwasher, Dish Hand, Kitchen Attendant, Kitchen Porter, Kitchen Staff, Kitchen Team Member: Catering Assistant, Food Services Assistant, Food Service Assistant, Catering Attendant > Cook, Cafe Assistant
Barista, Coffee Maker: Cafe All Rounder > Cafe Assistant, Waiter
Cafe Assistant, Cafe All Rounder, Cafe Worker, Cafe Attendant, Cafe Team Member > Barista, Waiter
Waiter, Food and Beverage Attendant, Restaurant Attendant, Food and Beverage Team Member, Food and Beverage Assistant, Floor Staff: Food Runner, Food and Beverage Associate, Restaurant Staff, Food and Beverage Expert, Front of House > Bartender, Cafe Assistant
Bartender, Bar Attendant, Mixologist, Bar Team Member, Food and Beverage Attendant: Bottle Shop Attendant > Waiter, Gaming Attendant
Hotel Receptionist, Front Office Agent, Front Desk Agent, Guest Service Agent, Guest Services Agent, Front Office Attendant, Guest Services Officer, Guest Service Officer: Night Auditor, Guest Experience, Front Office Trainee > Receptionist, Concierge
Housekeeper, Room Attendant, Housekeeping Attendant, Housekeeping, Hotel Cleaner, Public Area Attendant > Cleaner
Fast Food Worker, Crew Member, Restaurant Crew, Fast Food Assistant, Pizza Maker > Kitchenhand
Restaurant Manager, Cafe Manager, Venue Manager, Food and Beverage Manager, Hotel Manager, Duty Manager
Pastry Chef, Pastry Cook, Pastrycook, Patissier > Baker
Gaming Attendant, Table Games Dealer, Casino Dealer, Croupier
Concierge, Porter > Hotel Receptionist
Travel Consultant, Travel Agent, Travel Advisor
Tour Guide

[Events]
Event Coordinator, Event Officer, Event Assistant, Event Planner, Event Manager, Conference Coordinator, Event Producer, Events Executive

[Administration]
Administration Assistant, Administration Officer, Administrator, Office Assistant, Office Administrator, Administration Support, Administration Coordinator, Administration Clerk, Office Clerk, General Clerk, Clerical Assistant: Administration Trainee, Team Assistant, Business Support Officer, Business Support Assistant, Administration Support Officer, Office Support, Office All Rounder, Office Junior, Office Coordinator, Business Administration Trainee > Receptionist, Data Entry Operator, Executive Assistant, Secretary
Receptionist, Front Desk Officer, Reception: Front Desk Coordinator, Front Office Receptionist, Switchboard Operator > Administration Assistant, Concierge
Medical Receptionist, GP Receptionist, Medical Secretary, Clinic Receptionist > Receptionist, Ward Clerk
Ward Clerk > Medical Receptionist, Administration Officer
Executive Assistant, Personal Assistant, Executive Secretary: Executive Support Officer, Executive Support Assistant > Administration Assistant, Office Manager
Office Manager > Administration Coordinator, Executive Assistant
Data Entry Operator, Data Entry Clerk, Data Entry Officer, Data Entry Specialist, Data Entry, Data Input Operator > Administration Assistant
Records Officer, Records Clerk, Records Administrator
Project Coordinator, Project Administrator, Project Officer, Project Support Officer, Project Assistant, Program Officer, Program Coordinator > Project Manager, Administration Officer
Procurement Officer, Purchasing Officer, Procurement Specialist, Procurement Coordinator, Purchasing Coordinator, Purchasing Assistant, Procurement Analyst, Buyer > Contracts Administrator, Supply Chain Coordinator
Facilities Coordinator, Facilities Officer, Facilities Administrator, Facilities Assistant, Facilities Manager

[Customer Service]
Customer Service Officer, Customer Service Representative, Customer Service Consultant, Customer Service, Customer Support Officer, Customer Support Representative, Customer Care Consultant, Customer Care Representative, Customer Care Officer, Client Service Officer, Client Services Officer: Customer Support Specialist, Customer Support Agent, Customer Support, Customer Care, Contact Centre Consultant, Contact Centre Operator, Contact Centre Agent, Contact Centre Specialist, Contact Centre Representative, Customer Advisor, Customer Experience Officer, Customer Relations Officer, Member Services Officer, Member Services Consultant, Member Services Specialist, Client Service Representative, Patient Services Officer > Receptionist, Contact Centre Team Leader, Retail Assistant
Contact Centre Operator, Contact Centre Consultant, Contact Centre Agent, Contact Centre Representative, Contact Centre Specialist > Customer Service Officer
Customer Success Manager, Client Success Manager, Customer Success Specialist, Customer Success Associate > Account Manager

[Finance]
Accountant: Accounting Graduate, Graduate Accounting, Accounting Trainee, Accounting Cadet, Undergraduate Accountant > Auditor, Bookkeeper, Accounts Officer, Financial Analyst
Tax Accountant, Taxation Accountant, Tax Consultant, Tax Advisor, Tax Associate > Accountant
Auditor, Internal Auditor, External Auditor, Audit Associate, Audit Analyst, Audit Graduate, Audit Assistant > Accountant
Bookkeeper > Accounts Officer, Payroll Officer
Accounts Officer, Accounts Payable Officer, Accounts Receivable Officer, Accounts Assistant, Accounts Clerk, Accounts Administrator, Accounts Payable, Accounts Receivable, Finance Officer, Finance Assistant, Finance Administrator > Bookkeeper, Assistant Accountant, Credit Controller
Payroll Officer, Payroll Administrator, Payroll Clerk, Payroll Specialist, Payroll Coordinator, Payroll Assistant, Payroll Consultant, Payroll Advisor > Accounts Officer
Credit Controller, Credit Officer, Collections Officer, Collections Consultant, Billing Officer > Accounts Officer
Financial Analyst, Finance Analyst, Financial Planning Analyst, Commercial Analyst > Accountant, Investment Analyst
Investment Analyst, Investment Associate, Equity Analyst, Portfolio Analyst, Investment Operations Analyst, Investment Banking Analyst > Financial Analyst
Financial Planner, Financial Advisor, Wealth Advisor > Paraplanner, Client Services Officer
Paraplanner, Associate Financial Planner > Financial Planner
Mortgage Broker, Lending Specialist, Home Loan Specialist, Lending Officer, Loan Officer, Loans Officer, Loan Processor > Credit Analyst, Banking Consultant
Bank Teller, Banking Consultant, Personal Banker, Branch Banker, Banking Advisor, Customer Banking Specialist, Banker > Customer Service Officer
Claims Officer, Claims Consultant, Claims Assessor, Claims Specialist, Claims Advisor, Claims Analyst, Claims Administrator, Insurance Claims > Insurance Consultant, Case Manager
Insurance Broker, Insurance Consultant, Insurance Advisor, Insurance Officer > Claims Officer, Underwriter
Underwriter, Assistant Underwriter, Underwriting Assistant
Actuary, Actuarial Analyst, Actuarial Graduate, Actuarial Associate > Data Analyst
Economist, Economic Analyst
Risk Analyst, Credit Risk Analyst, Operational Risk Analyst, Risk Officer, Risk Advisor > Compliance Officer
Fraud Analyst, Financial Crime Analyst, Fraud and Scams Analyst, AML Analyst, KYC Analyst > Compliance Officer

[Legal]
Lawyer, Solicitor, Legal Practitioner, Attorney, Associate Lawyer: Legal Counsel, Legal Graduate, Law Graduate, Legal Trainee, Trainee Solicitor > Paralegal, Law Clerk, Legal Assistant, Barrister
Paralegal, Legal Assistant, Law Clerk, Legal Secretary, Legal Administrator, Legal Support Officer, Legal Administration Assistant, Legal Clerk > Lawyer, Conveyancer
Conveyancer, Conveyancing Clerk, Conveyancing Paralegal, Settlements Officer, Settlement Officer, Settlement Agent, Conveyancing Secretary > Paralegal

[Human Resources]
HR Officer, HR Advisor, HR Coordinator, HR Assistant, HR Administrator, HR Generalist, HR Business Partner, HR Consultant, HR Specialist, HR Associate, People and Culture Advisor, People and Culture Officer, People and Culture Coordinator, People and Culture Business Partner, People and Culture Partner, People Partner: HR Graduate, HR Intern, HR Administration, People and Culture Administrator, People and Culture Assistant, People and Culture Generalist, People Operations, People Coordinator, People Advisor > HR Manager, Recruitment Consultant, Learning and Development Coordinator
HR Manager, People and Culture Manager, Head of People
Recruitment Consultant, Recruiter, Talent Acquisition Specialist, Talent Acquisition Partner, Talent Acquisition Consultant, Talent Acquisition Advisor, Recruitment Officer, Recruitment Coordinator, Recruitment Advisor, Recruitment Specialist: Talent Partner, Talent Acquisition, Recruitment Resourcer, Recruitment Administrator, Talent Sourcer, Candidate Manager > HR Advisor
Learning and Development Coordinator, Learning and Development Advisor, Learning and Development Consultant, Learning and Development Specialist, Training Coordinator, Training Officer, Learning Advisor, Learning Designer, Instructional Designer > HR Advisor, Trainer and Assessor

[Health & Safety]
WHS Advisor, WHS Officer, WHS Coordinator, WHS Consultant, WHS Specialist, Safety Advisor, Safety Officer, Safety Coordinator, Safety Specialist, Safety Consultant, WHS Business Partner: WHS Manager, Safety Manager, WHS Administrator, Injury Management Advisor > Compliance Officer, Environmental Advisor

[Business]
Business Analyst, IT Business Analyst, Business Systems Analyst, Technical Business Analyst: Process Analyst, Digital Business Analyst > Data Analyst, Systems Analyst, Project Coordinator
Project Manager, Project Lead: IT Project Manager, Construction Project Manager, Assistant Project Manager, Junior Project Manager > Program Manager, Project Coordinator
Management Consultant, Strategy Consultant, Business Consultant, Strategy Analyst, Consulting Analyst > Business Analyst
Operations Analyst, Operations Coordinator, Operations Officer, Operations Administrator, Operations Assistant > Operations Manager
Operations Manager, Business Manager, Branch Manager
Compliance Officer, Compliance Advisor, Compliance Analyst, Compliance Specialist, Compliance Coordinator, Compliance Consultant, Risk and Compliance Officer, Regulatory Compliance Officer: Compliance Associate, Compliance Administrator > Governance Officer, Risk Analyst, Regulatory Affairs Officer
Quality Officer, Quality Assurance Officer, Quality Coordinator, Quality Advisor, Quality Assurance Coordinator, Quality Assurance Specialist, Quality Control Officer: Quality Inspector, Quality Controller, Quality Assurance Technician, Quality Control Technician, Quality Manager > Compliance Officer

[Government & Policy]
Policy Officer, Policy Advisor, Policy Analyst, Policy and Research Officer, Policy and Project Officer > Project Officer, Research Officer
Governance Officer, Governance Advisor, Governance Coordinator > Compliance Officer
Grants Officer, Grants Coordinator

[Marketing]
Marketing Coordinator, Marketing Assistant, Marketing Officer, Marketing Specialist, Marketing Executive, Marketing Associate, Marketing Advisor, Marketing Consultant: Marketing Graduate, Marketing Trainee, Marketing Administrator, Digital Marketer, Marketing Intern, Marketing and Communications Officer, Marketing and Events Coordinator, Brand Coordinator, Brand Associate > Communications Officer, Social Media Coordinator, Marketing Manager, Brand Manager
Digital Marketing Specialist, Digital Marketing Coordinator, Digital Marketing Executive, Digital Marketer, SEO Specialist, SEM Specialist, Paid Media Specialist, Performance Marketing Specialist > Marketing Coordinator
Social Media Coordinator, Social Media Manager, Social Media Specialist, Social Media Officer, Social Media Assistant, Social Media Executive, Community Manager > Content Creator, Marketing Coordinator
Content Creator, Content Producer, Digital Content Producer, Digital Content Coordinator, Content Coordinator, Content Specialist > Social Media Coordinator, Copywriter

[Media & Communications]
Communications Officer, Communications Advisor, Communications Coordinator, Communications Specialist, Communications Consultant, Public Relations Officer, PR Coordinator, Media Officer, Media Advisor, Corporate Communications Officer: Communications Assistant, Public Relations Coordinator, Public Relations Consultant, Communications and Engagement Officer > Marketing Coordinator, Journalist
Journalist, Reporter, News Reporter > Editor, Producer, Copywriter
Copywriter, Content Writer > Editor, Technical Writer
Writer: Copywriter, Content Writer
Editor: Copy Editor, Sub Editor > Copywriter
Photographer > Videographer
Videographer, Video Editor, Video Producer > Photographer, Content Creator

[Design]
Graphic Designer, Visual Designer, Creative Designer, Brand Designer, Digital Designer: Graphic Design, Finished Artist > UX Designer, Marketing Coordinator
UX Designer, UI Designer, UX UI Designer, Product Designer, Experience Designer, Interaction Designer, User Experience Designer > Graphic Designer, UX Researcher
Interior Designer, Interior Architect, Interior Decorator > Drafter
Fashion Designer

[Retail]
Retail Assistant, Sales Assistant, Shop Assistant, Sales Associate, Retail Associate, Retail Sales Assistant, Retail Team Member, Store Assistant, Retail Salesperson: Retail Sales, Store Team Member, Store Associate, Retail Sales Associate, Retail Sales Consultant, Retail Consultant, Retail Worker, Retail Professional, Retail Stylist, Sales Stylist, Fashion Stylist, Christmas Casual, Shop Attendant, Showroom Consultant, Customer Assistant > Checkout Operator, Store Manager, Customer Service Officer, Visual Merchandiser
Checkout Operator, Cashier, Checkout Assistant, Supermarket Assistant, Grocery Assistant, Supermarket Team Member > Retail Assistant, Nightfiller
Nightfiller, Nightfill Team Member, Nightfill, Shelf Stacker, Shelf Filler, Stock Filler > Checkout Operator, Storeperson
Store Manager, Shop Manager, Retail Manager, Boutique Manager, Retail Store Manager: Assistant Store Manager, Retail Supervisor, Retail Assistant Manager > Retail Assistant
Visual Merchandiser, Merchandiser, Retail Merchandiser > Retail Assistant
Retail Buyer, Assistant Buyer, Merchandise Planner, Fashion Buyer

[Sales]
Sales Representative, Sales Executive, Sales Consultant, Account Executive, Field Sales Representative, Territory Manager, Sales Specialist: Territory Sales Representative, Sales Development Representative, Business Development Representative, Sales Agent, Inside Sales Representative, Sales Advisor, Sales Trainee, Sales Graduate > Account Manager, Business Development Manager
Account Manager, Key Account Manager, Client Relationship Manager, Relationship Manager, Client Manager: Account Coordinator > Sales Representative, Customer Success Manager
Business Development Manager, Business Development Executive, Business Development Representative, Business Development Consultant, Business Development Associate, Business Developer > Sales Representative, Account Manager
Sales Coordinator, Sales Administrator, Sales Support Officer, Sales Support > Administration Assistant, Sales Representative
Telemarketer, Telesales Consultant, Outbound Sales Consultant, Telesales > Contact Centre Operator
Fundraiser, Fundraising Coordinator, Fundraising Officer
Automotive Sales Consultant, Car Salesperson, Vehicle Sales Consultant

[Real Estate]
Real Estate Agent, Real Estate Sales Agent, Real Estate Salesperson, Real Estate Sales Associate, Real Estate Sales Consultant, Property Consultant, Residential Sales Consultant, Property Sales Consultant: Real Estate Trainee, Real Estate Cadet > Property Manager, Leasing Consultant
Property Manager, Residential Property Manager, Commercial Property Manager, Assistant Property Manager, Property Officer: Property Management, Tenancy Manager > Leasing Consultant, Strata Manager, Real Estate Agent
Leasing Consultant, Leasing Agent, Leasing Officer > Property Manager
Strata Manager, Body Corporate Manager, Strata Community Manager > Property Manager
Property Valuer, Valuer, Assistant Valuer

[Engineering]
Engineer
Civil Engineer, Civil Design Engineer, Civil Project Engineer, Civil Site Engineer > Structural Engineer, Site Engineer, Project Engineer, Geotechnical Engineer
Structural Engineer, Structural Design Engineer > Civil Engineer
Site Engineer, Project Engineer > Civil Engineer
Mechanical Engineer, Mechanical Design Engineer, Mechanical Project Engineer > Mechatronics Engineer, Manufacturing Engineer, Building Services Engineer
Electrical Engineer, Electrical Design Engineer, Electrical Project Engineer: Power Systems Engineer > Electronics Engineer, Controls Engineer
Chemical Engineer, Process Engineer > Environmental Engineer
Environmental Engineer > Environmental Scientist
Mining Engineer > Geotechnical Engineer
Geotechnical Engineer > Civil Engineer
Biomedical Engineer, Biomedical Technician
Aerospace Engineer, Aeronautical Engineer > Mechanical Engineer
Mechatronics Engineer, Mechatronic Engineer, Robotics Engineer, Automation Engineer, Controls Engineer, Control Systems Engineer > Mechanical Engineer, Electrical Engineer
Manufacturing Engineer, Production Engineer, Industrial Engineer > Mechanical Engineer
Metallurgist, Metallurgical Engineer, Materials Engineer
Water Engineer, Hydraulic Engineer, Water Resources Engineer > Civil Engineer
Traffic Engineer, Transport Engineer, Transport Planner > Civil Engineer
Building Services Engineer, HVAC Engineer, Mechanical Services Engineer, Electrical Services Engineer > Mechanical Engineer
Fire Engineer, Fire Safety Engineer
Reliability Engineer, Maintenance Engineer, Asset Engineer > Mechanical Engineer
Electronics Engineer, Hardware Engineer, FPGA Engineer > Electrical Engineer, Embedded Software Engineer
Telecommunications Engineer, RF Engineer, Radio Engineer > Network Engineer
Drafter, CAD Drafter, CAD Technician, CAD Operator, CAD Designer: Civil Drafter, Structural Drafter, Mechanical Drafter, Architectural Drafter, BIM Modeller, Revit Modeller > Architect
Surveyor, Land Surveyor, Engineering Surveyor, Mine Surveyor > Survey Assistant
Survey Assistant, Survey Technician

[Architecture & Planning]
Architect: Architectural Graduate, Graduate of Architecture, Architectural Designer, Architectural Assistant > Drafter, Interior Designer, Landscape Architect
Landscape Architect
Town Planner, Urban Planner, City Planner, Statutory Planner, Strategic Planner, Urban and Regional Planner, Development Assessment Planner, Planning Officer

[Science]
Scientist: Research Scientist
Research Scientist > Research Assistant
Research Assistant, Research Officer, Research Associate, Research Support Officer > Research Fellow, Laboratory Technician
Research Fellow, Postdoctoral Fellow, Post-doctoral Fellow, Postdoctoral Researcher > Research Associate
Laboratory Technician, Laboratory Assistant, Laboratory Analyst, Science Technician, Laboratory Officer, Laboratory Attendant > Medical Scientist, Research Assistant
Environmental Scientist, Environmental Consultant, Environmental Advisor, Environmental Officer, Environment Officer, Environment Advisor, Environmental Specialist: Environmental Graduate > Ecologist, Environmental Engineer
Ecologist > Environmental Scientist
Geologist, Geoscientist > Geophysicist, Hydrogeologist
Chemist, Analytical Chemist, Laboratory Chemist > Laboratory Technician
Microbiologist, Biologist, Biotechnologist, Molecular Biologist
Food Technologist, Food Scientist
Agronomist > Farm Manager
Statistician, Biostatistician > Data Analyst
GIS Analyst, GIS Officer, Geospatial Analyst, Spatial Analyst, GIS Specialist

[Software]
Software Engineer, Software Developer, Programmer, Computer Programmer: Full Stack Engineer, Full Stack Developer, Backend Engineer, Backend Developer, Frontend Engineer, Frontend Developer, Web Developer, Web Engineer, Application Developer, Mobile Developer, Mobile Engineer, iOS Developer, iOS Engineer, Android Developer, Android Engineer, Forward Deployed Engineer, Java Developer, Java Engineer, Python Developer, Python Engineer, .NET Developer, .NET Engineer, C# Developer, C++ Developer, JavaScript Developer, React Developer, Node Developer, PHP Developer, Analyst Programmer > DevOps Engineer, Data Engineer, Machine Learning Engineer, Test Engineer, Embedded Software Engineer
Developer: Software Developer
Frontend Developer, Frontend Engineer, Web Developer, UI Developer, UI Engineer, React Developer > Full Stack Developer
Backend Developer, Backend Engineer > Full Stack Developer
Full Stack Developer, Full Stack Engineer > Software Engineer
Mobile Developer, Mobile Engineer, iOS Developer, iOS Engineer, Android Developer, Android Engineer
DevOps Engineer, Site Reliability Engineer, Platform Engineer, Cloud Engineer, Infrastructure Engineer, Cloud Operations Engineer > Systems Engineer, Software Engineer
Test Engineer, QA Engineer, Software Tester, Test Analyst, QA Analyst, QA Tester, Automation Tester, Software Test Engineer, Test Automation Engineer, SDET > Software Engineer
Embedded Software Engineer, Embedded Engineer, Firmware Engineer > Hardware Engineer
Game Developer, Game Programmer, Gameplay Programmer, Gameplay Engineer, Unity Developer, Unreal Engine Programmer
Solution Architect, Solutions Architect, Cloud Architect, Technical Architect, Software Architect, Enterprise Architect > Software Engineer
Salesforce Developer, Salesforce Administrator, Salesforce Consultant

[Data]
Data Analyst, Reporting Analyst, Insights Analyst, Analytics Analyst, BI Analyst, Business Intelligence Analyst, Data Insights Analyst, Data and Reporting Analyst > Data Scientist, Business Analyst, Data Engineer
Data Scientist, Decision Scientist > Data Analyst, Machine Learning Engineer
Data Engineer, Analytics Engineer, Data Platform Engineer, ETL Developer, BI Developer, Business Intelligence Developer, Data Warehouse Developer > Data Analyst, Software Engineer
Database Administrator, SQL Developer, Database Developer > Data Engineer

[AI / ML]
AI Engineer, Machine Learning Engineer, Applied AI Engineer, MLOps Engineer > Data Scientist, Research Engineer, Applied Scientist
Research Engineer, Machine Learning Researcher, AI Researcher, AI Research Scientist, Applied Scientist, AI Scientist > AI Engineer

[Cyber Security]
Cyber Security Analyst, Security Analyst, Information Security Analyst, SOC Analyst, Security Operations Analyst, Cyber Defence Analyst, Cyber Security Specialist, Cyber Security Consultant, Cyber Security Advisor > Cyber Security Engineer, Penetration Tester, GRC Analyst
Cyber Security Engineer, Security Engineer, Information Security Engineer, Network Security Engineer > Cyber Security Analyst
Penetration Tester, Ethical Hacker, Offensive Security Engineer > Cyber Security Analyst

[IT]
IT Support Officer, IT Support, IT Support Technician, IT Support Analyst, IT Support Engineer, IT Support Specialist, Help Desk Analyst, Help Desk Technician, Help Desk Officer, Service Desk Analyst, Service Desk Officer, Service Desk Agent, Desktop Support Technician, Desktop Support Engineer, IT Technician, IT Officer, IT Assistant: Help Desk, Desktop Support, Technical Support Officer, Technical Support Analyst, Technical Support Engineer, Technical Support Specialist, Technical Support, Level 1 Support, Technology Support Specialist, Systems Support Officer, End User Support, IT Onsite Support, IT Trainee, IT Cadet > Systems Administrator, Network Engineer
Systems Administrator, IT Administrator, IT Systems Administrator, Linux Administrator, Windows Administrator, IT Services Administrator > Systems Engineer, IT Support Officer, Network Engineer, Cloud Engineer
Network Engineer, Network Administrator, Network Technician, Network Specialist, Network Operations Analyst > Systems Administrator
Systems Analyst, IT Systems Analyst > Business Analyst

[Product]
Product Manager, Product Owner, Associate Product Manager, Technical Product Manager > Product Analyst, Business Analyst
Scrum Master, Agile Coach, Iteration Manager > Project Manager

[Quant & Finance]
Quantitative Analyst, Quant Analyst, Quantitative Researcher, Quant Researcher, Quant > Quantitative Trader, Quantitative Developer
Trader, Trading Analyst, Quantitative Trader, Trading Operations Analyst > Quantitative Analyst

[Public Safety]
Security Guard, Security Officer, Crowd Controller, Static Guard, Security Patrol Officer, Mobile Patrol Officer, Loss Prevention Officer: Concierge Security, Control Room Operator > Correctional Officer
Police Officer, Police Recruit, Constable, Protective Services Officer
Firefighter, Fire Officer
Correctional Officer, Corrections Officer, Custodial Officer, Prison Officer, Custodial Correctional Officer, Detention Officer > Security Officer
Parking Officer, Parking Inspector > Ranger
Ranger, Council Ranger, Park Ranger, Local Laws Officer > Parking Officer
Border Force Officer, Customs Officer, Biosecurity Officer
Lifeguard, Pool Lifeguard > Swimming Teacher

[Cleaning]
Cleaner, Commercial Cleaner, Cleaning Assistant, Cleaning Attendant, Cleaning Operator, Cleaning Team Member: Cleaning Supervisor > Housekeeper, Laundry Assistant
Laundry Assistant, Laundry Attendant, Laundry Worker > Cleaner

[Manufacturing & Mining]
Process Worker, Factory Worker, Factory Hand, Production Operator, Production Worker, Machine Operator, Manufacturing Operator, Assembly Worker, Production Team Member, Process Operator, Manufacturing Worker: Assembler, Packer, Production Labourer > Storeperson, Labourer
Miner, Mine Worker, Underground Miner, Underground Operator, Mining Operator, Nipper > Plant Operator, Driller
Driller, Driller's Offsider > Miner
Meat Worker, Abattoir Worker, Boner, Slicer, Meat Processing Worker > Process Worker

[Agriculture]
Farmhand, Farm Worker, Farm Labourer, Station Hand, Stockperson, Farm Assistant, Dairy Hand, Dairy Farm Worker, Jackaroo, Jillaroo > Fruit Picker, Farm Manager
Fruit Picker, Harvest Worker, Harvest Labourer, Fruit Packer, Vineyard Worker, Orchard Worker > Farmhand
Animal Attendant, Kennel Hand, Kennel Attendant, Cattery Attendant > Veterinary Nurse, Dog Groomer
Dog Groomer, Pet Groomer

[Beauty]
Hairdresser, Hairstylist, Barber, Hair Colourist: Hairdressing Apprentice, Apprentice Hairdressing > Salon Assistant
Beauty Therapist, Beautician, Dermal Therapist, Dermal Clinician, Skin Therapist, Laser Technician > Nail Technician, Makeup Artist
Nail Technician, Lash Technician, Nail Artist > Beauty Therapist
Makeup Artist, Beauty Advisor, Beauty Consultant > Beauty Therapist

[Sport & Fitness]
Personal Trainer, Fitness Instructor, Gym Instructor, Fitness Coach, Fitness Trainer, Group Fitness Instructor > Exercise Physiologist, Sports Coach
Swimming Teacher, Swim Teacher, Swimming Instructor, Swim Instructor, Learn to Swim Instructor > Lifeguard
Sports Coach, Gymnastics Coach, Tennis Coach, Football Coach, Sports Assistant
"""

# Industries and fields of study, for people who search for "Hospitality" rather than one job in it. These are the
# jobs to ask search engines for. Titles are also matched by the categories in INDUSTRIES.
FIELDS = {
    "Nursing": ["Nurse", "Registered Nurse", "Enrolled Nurse"],
    "Midwifery": ["Midwife"],
    "Healthcare": ["Registered Nurse", "Enrolled Nurse", "Doctor", "Physiotherapist", "Occupational Therapist",
                   "Radiographer", "Pharmacist", "Paramedic", "Allied Health Assistant", "Wardsperson",
                   "Assistant in Nursing"],
    "Allied Health": ["Physiotherapist", "Occupational Therapist", "Speech Pathologist", "Dietitian", "Podiatrist",
                      "Psychologist", "Exercise Physiologist", "Radiographer", "Social Worker",
                      "Allied Health Assistant"],
    "Medicine": ["Doctor"],
    "Dentistry": ["Dentist"],
    "Physiotherapy": ["Physiotherapist"],
    "Occupational Therapy": ["Occupational Therapist"],
    "Speech Pathology": ["Speech Pathologist"],
    "Pharmacy": ["Pharmacist"],
    "Psychology": ["Psychologist"],
    "Aged Care": ["Aged Care Worker"],
    "Disability": ["Disability Support Worker"],
    "Childcare": ["Childcare Worker"],
    "Early Childhood Education": ["Childcare Worker", "Early Childhood Teacher"],
    "Community Services": ["Community Support Worker", "Case Manager", "Youth Worker", "Social Worker",
                           "Disability Support Worker", "Child Protection Practitioner"],
    "Social Work": ["Social Worker"],
    "Teaching": ["Teacher"],
    "Education": ["Teacher", "Teacher Aide", "Childcare Worker", "Tutor", "Lecturer"],
    "Trades": ["Electrician", "Carpenter", "Plumber", "Mechanic", "Fitter and Turner", "Boilermaker", "HVAC Technician",
               "Painter", "Bricklayer", "Maintenance Technician", "Trades Assistant", "Tradesperson"],
    "Construction": ["Labourer", "Carpenter", "Builder", "Concreter", "Site Supervisor", "Construction Manager",
                     "Site Engineer", "Plant Operator", "Contracts Administrator", "Estimator", "Traffic Controller"],
    "Carpentry": ["Carpenter"],
    "Plumbing": ["Plumber"],
    "Electrical": ["Electrician", "Electrical Engineer"],
    "Automotive": ["Mechanic", "Diesel Mechanic", "Automotive Electrician", "Panelbeater", "Spray Painter"],
    "Hospitality": ["Chef", "Cook", "Kitchenhand", "Barista", "Waiter", "Bartender", "Hotel Receptionist",
                    "Housekeeper", "Restaurant Manager", "Cafe Assistant"],
    "Cooking": ["Chef", "Cook"],
    "Tourism": ["Travel Consultant", "Tour Guide", "Hotel Receptionist"],
    "Events": ["Event Coordinator"],
    "Retail": ["Retail Assistant", "Checkout Operator", "Nightfiller", "Store Manager", "Visual Merchandiser"],
    "Sales": ["Sales Representative", "Account Manager", "Business Development Manager", "Sales Coordinator"],
    "Real Estate": ["Real Estate Agent", "Property Manager", "Leasing Consultant"],
    "Property": ["Property Manager", "Real Estate Agent", "Leasing Consultant", "Property Valuer", "Strata Manager"],
    "Customer Support": ["Customer Service Officer"],
    "Administration": ["Administration Assistant", "Receptionist", "Data Entry Operator", "Executive Assistant",
                       "Office Manager"],
    "Office Work": ["Administration Assistant", "Receptionist", "Data Entry Operator"],
    "Driving": ["Driver", "Truck Driver", "Delivery Driver", "Bus Driver"],
    "Transport": ["Truck Driver", "Delivery Driver", "Bus Driver", "Train Driver", "Transport Allocator",
                  "Logistics Coordinator"],
    "Warehouse": ["Storeperson", "Forklift Driver", "Inventory Officer"],
    "Warehousing": ["Storeperson", "Forklift Driver", "Inventory Officer"],
    "Logistics": ["Logistics Coordinator", "Supply Chain Coordinator", "Storeperson", "Transport Allocator"],
    "Supply Chain": ["Supply Chain Coordinator", "Logistics Coordinator", "Procurement Officer"],
    "Procurement": ["Procurement Officer"],
    "Manufacturing": ["Process Worker", "Machinist", "Fitter and Turner", "Manufacturing Engineer"],
    "Mining": ["Miner", "Driller", "Plant Operator", "Mining Engineer", "Geologist"],
    "Agriculture": ["Farmhand", "Fruit Picker", "Agronomist"],
    "Farming": ["Farmhand", "Fruit Picker"],
    "Security": ["Security Guard", "Cyber Security Analyst"],
    "Emergency Services": ["Paramedic", "Firefighter", "Police Officer"],
    "Cleaning": ["Cleaner"],
    "Beauty": ["Beauty Therapist", "Hairdresser", "Nail Technician"],
    "Hairdressing": ["Hairdresser"],
    "Fitness": ["Personal Trainer", "Swimming Teacher"],
    "Law": ["Lawyer", "Paralegal"],
    "Legal": ["Lawyer", "Paralegal", "Conveyancer"],
    "Accounting": ["Accountant", "Accounts Officer", "Bookkeeper"],
    "Finance": ["Financial Analyst", "Finance Graduate", "Banking Graduate", "Accountant", "Accounts Officer"],
    "Banking": ["Bank Teller", "Mortgage Broker", "Banking Graduate", "Investment Analyst"],
    "Insurance": ["Claims Officer", "Insurance Broker", "Underwriter"],
    "Marketing": ["Marketing Coordinator", "Digital Marketing Specialist", "Social Media Coordinator"],
    "Communications": ["Communications Officer"],
    "Public Relations": ["Communications Officer"],
    "Media": ["Journalist", "Editor", "Videographer", "Content Creator"],
    "Journalism": ["Journalist"],
    "Design": ["Graphic Designer", "UX Designer", "Interior Designer"],
    "Human Resources": ["HR Officer", "HR Manager"],
    "Recruitment": ["Recruitment Consultant"],
    "Health and Safety": ["WHS Advisor"],
    "Project Management": ["Project Manager", "Project Coordinator"],
    "Architecture": ["Architect"],
    "Urban Planning": ["Town Planner"],
    "Engineering": ["Engineer"],
    "Science": ["Scientist", "Laboratory Technician", "Research Assistant", "Environmental Scientist", "Chemist"],
    "Environment": ["Environmental Scientist", "Ecologist", "Environmental Engineer"],
    "Government": ["Policy Officer", "Project Officer", "Administration Officer"],
    "IT": ["IT Support Officer", "Systems Administrator", "Network Engineer", "Software Engineer",
           "Business Analyst", "Cyber Security Analyst"],
    "Information Technology": ["IT Support Officer", "Systems Administrator", "Network Engineer", "Software Engineer",
                               "Business Analyst", "Cyber Security Analyst"],
    "Technology": ["Software Engineer", "IT Support Officer", "Data Analyst", "Cyber Security Analyst",
                   "Business Analyst"],
    "Cyber Security": ["Cyber Security Analyst", "Cyber Security Engineer"],
    "Data": ["Data Analyst", "Data Scientist", "Data Engineer"],
}
# People often start these jobs without experience. An ad for one counts as entry level unless it asks for experience.
BEGINNER_JOBS = (
    "Retail Assistant", "Checkout Operator", "Nightfiller", "Kitchenhand", "Waiter", "Cafe Assistant", "Fast Food Worker",
    "Housekeeper", "Cleaner", "Laundry Assistant", "Labourer", "Construction Labourer", "Trades Assistant", "Storeperson",
    "Process Worker", "Delivery Driver", "Receptionist", "Administration Assistant", "Data Entry Operator",
    "Customer Service Officer", "Contact Centre Operator", "Telemarketer", "Assistant in Nursing", "Aged Care Worker",
    "Disability Support Worker", "Childcare Worker", "Teacher Aide", "Tutor", "Security Guard", "Farmhand", "Fruit Picker",
    "Animal Attendant", "Wardsperson", "Lifeguard", "Meat Worker", "Traffic Controller", "Paralegal",
)
TECHNICAL = ("Software", "Data", "AI / ML", "Cyber Security", "IT")
INDUSTRIES = {
    "Healthcare": ("Healthcare", "Nursing"), "Community Services": ("Community & Care",), "Education": ("Education",),
    "Trades": ("Trades",), "Construction": ("Construction",), "Hospitality": ("Hospitality",), "Events": ("Events",),
    "Retail": ("Retail",), "Sales": ("Sales",), "Real Estate": ("Real Estate",), "Property": ("Real Estate",),
    "Customer Support": ("Customer Service",), "Administration": ("Administration",),
    "Transport": ("Transport & Logistics",), "Manufacturing": ("Manufacturing & Mining",),
    "Mining": ("Manufacturing & Mining",), "Agriculture": ("Agriculture",), "Farming": ("Agriculture",),
    "Cleaning": ("Cleaning",), "Beauty": ("Beauty",), "Fitness": ("Sport & Fitness",), "Legal": ("Legal",),
    "Law": ("Legal",), "Finance": ("Finance",), "Marketing": ("Marketing",), "Media": ("Media & Communications",),
    "Design": ("Design",), "Human Resources": ("Human Resources",), "Engineering": ("Engineering",),
    "Science": ("Science",), "Government": ("Government & Policy",), "IT": TECHNICAL,
    "Information Technology": TECHNICAL, "Technology": TECHNICAL, "Cyber Security": ("Cyber Security",),
    "Data": ("Data",),
}

# Categories for occupations that only appear in the ABS list, by the start of their code. The longest match wins.
OSCA_CATEGORIES = {
    "111": "Business", "112": "Sales", "113": "IT", "12": "Business", "13": "Construction",
    "132": "Manufacturing & Mining", "133": "Transport & Logistics", "14": "Healthcare", "149": "Business",
    "1492": "Public Safety", "1494": "Public Safety", "15": "Agriculture", "161": "Hospitality", "162": "Retail",
    "17": "Business", "1721": "Customer Service", "1722": "Events", "1724": "Beauty", "1725": "Transport & Logistics",
    "21": "Finance", "22": "Business", "221": "Marketing", "2212": "Media & Communications", "2214": "Sales",
    "2216": "Sales", "222": "Human Resources", "2231": "Science", "2232": "Data", "2233": "Government & Policy",
    "2235": "Real Estate", "23": "Media & Communications", "232": "Science", "2321": "Education",
    "2322": "Community & Care", "24": "Science", "241": "Architecture & Planning", "242": "Design",
    "243": "Engineering", "25": "Education", "26": "Healthcare", "265": "Nursing", "27": "IT",
    "271": "Cyber Security", "273": "Software", "28": "Legal", "29": "Transport & Logistics", "31": "Science",
    "312": "Architecture & Planning", "313": "Engineering", "314": "IT", "32": "Hospitality", "33": "Trades",
    "34": "Agriculture", "35": "Trades", "36": "Construction", "37": "Construction", "38": "Trades", "39": "Trades",
    "3912": "Media & Communications", "3913": "Media & Communications", "3914": "Manufacturing & Mining",
    "392": "Beauty", "3991": "Manufacturing & Mining", "3992": "Manufacturing & Mining", "41": "Community & Care",
    "42": "Community & Care", "43": "Education", "44": "Healthcare", "45": "Public Safety", "46": "Sport & Fitness",
    "461": "Community & Care", "4611": "Beauty", "4612": "Beauty", "4614": "Agriculture", "4615": "Education",
    "4616": "Hospitality", "4617": "Hospitality", "4618": "Hospitality", "47": "Hospitality",
    "51": "Administration", "52": "Legal", "522": "Administration", "53": "Finance", "54": "Finance",
    "55": "Administration", "551": "Customer Service", "56": "Administration", "57": "Transport & Logistics",
    "59": "Administration", "61": "Retail", "62": "Sales", "622": "Real Estate", "63": "Retail",
    "71": "Transport & Logistics", "72": "Transport & Logistics", "73": "Manufacturing & Mining",
    "74": "Construction", "81": "Cleaning", "82": "Construction", "83": "Manufacturing & Mining",
    "84": "Agriculture", "85": "Hospitality", "891": "Transport & Logistics", "89": "Trades",
}

# For titles without a known occupation, such as "Clinical Programs Lead". The first group with a match wins.
KEYWORDS = {category: frozenset(words.split()) for category, words in {
    "Nursing": "nurse nursing midwifery",
    "Healthcare": "clinical medical medicine health healthcare hospital patient therapy therapist dental pharmacy "
                  "surgical pathology oncology veterinary physiotherapy",
    "Education": "teacher teaching school tutor education student kindergarten",
    "Community & Care": "care disability community youth welfare childcare ndis",
    "Legal": "legal law",
    "Human Resources": "human recruitment",
    "Health & Safety": "whs",
    "Cyber Security": "cybersecurity",
    "AI / ML": "ai ml llm",
    "Data": "data analytics insight",
    "Software": "software developer devop cloud frontend backend fullstack",
    "IT": "it helpdesk network desktop",
    "Marketing": "marketing brand seo advertising",
    "Media & Communications": "communication media journalism editorial content",
    "Design": "design designer creative ux ui",
    "Finance": "finance financial accounting accounts audit tax payroll banking treasury credit actuarial insurance "
               "claim reconciliation securities wealth",
    "Product": "product",
    "Construction": "construction building civil",
    "Engineering": "engineer mechanical electrical",
    "Trades": "trade tradesperson technician mechanic apprentice maintenance maintainer workshop serviceperson hvac",
    "Retail": "retail store shop merchandising",
    "Sales": "sale account partnership",
    "Events": "event",
    "Customer Service": "customer contactcentre client member",
    "Hospitality": "hospitality culinary kitchen cafe restaurant hotel food beverage bar guest",
    "Transport & Logistics": "warehouse logistics freight transport driver supply fleet",
    "Cleaning": "cleaning cleaner",
    "Agriculture": "farm agriculture agricultural horticulture",
    "Manufacturing & Mining": "manufacturing production mining mine factory",
    "Public Safety": "security police emergency",
    "Science": "research laboratory science scientist",
    "Government & Policy": "policy government regulatory",
    "Administration": "administration office secretary clerk",
    "Business": "project program operation business strategy consultant consulting governance risk compliance quality "
                "procurement purchasing",
}.items()}
