"""Labelled job and resume pairs for measuring the ranking and the parser.

Everything here is invented: no real person, employer or resume. The grades were written by hand,
before any score was calculated. Two things were later chosen with its help: the credit for a skill that is
only listed (on five of the jobs, see `skill_credit.py`), and corrections to the parser (on the first three
layouts). It is therefore not an independent test of the engine.

Grades: 3 meets the requirements, 2 meets them in part, 1 related but not suitable now, 0 unrelated.
A resume written for one job counts as 0 for the others, unless `also` says otherwise.

Each job has six resumes of these kinds:

    same_words    a strong candidate who uses the wording of the advert
    other_words   a strong candidate who describes the same work differently
    partial       the right field, but an important requirement is missing
    listed_only   lists the requested skills, with work history in another field
    adjacent      a neighbouring profession
    junior        the right field, with too little experience
"""

from dataclasses import dataclass, field

from app.nlp.matching import JobProfile


@dataclass
class Sample:
    job: str
    kind: str
    grade: int
    name: str
    headline: str
    summary: str
    roles: list[tuple[str, str, str, str, list[str]]]  # title, company, start, end ("" = now), bullets
    degree: tuple[str, str, str, str]  # level, text, institution, year
    skills: str
    also: dict[str, int] = field(default_factory=dict)


JOBS: dict[str, JobProfile] = {
    "java": JobProfile(
        title="Java Backend Engineer",
        description="You will build the services behind our insurance claims platform.",
        responsibilities=("Develop microservices in Java and Spring Boot", "Design event-driven integrations with Apache Kafka",
                          "Optimise queries in Oracle Database", "Write automated unit and integration tests"),
        qualifications=("Experience running services in production", "Solid knowledge of REST API design"),
        required_skills=("Java", "Spring Boot", "Apache Kafka", "Oracle Database"), preferred_skills=("Docker", "JUnit"),
        min_years=4, education_level="bachelor", education_fields=("Computer Science", "Software Engineering")),
    "ml": JobProfile(
        title="Machine Learning Engineer",
        description="You will bring models from research into a product used by online shops.",
        responsibilities=("Train and evaluate machine learning models", "Deploy models to production and monitor their quality",
                          "Build feature pipelines from raw event data", "Work with data scientists to improve recommendations"),
        qualifications=("Strong Python skills", "Experience with deep learning frameworks"),
        required_skills=("Python", "Machine Learning", "PyTorch", "SQL"), preferred_skills=("Docker", "Apache Spark"),
        min_years=3, education_level="master", education_fields=("Computer Science", "Statistics")),
    "nurse": JobProfile(
        title="Intensive Care Nurse",
        description="Join the intensive care unit of a regional hospital.",
        responsibilities=("Provide patient care for critically ill adults", "Monitor vital signs and ventilators",
                          "Administer medication and intravenous therapy", "Record observations in electronic health records"),
        qualifications=("Registered nurse with intensive care experience", "Able to stay calm in emergencies"),
        required_skills=("Patient Care", "Medication Administration", "Electronic Health Records"), preferred_skills=("CPR",),
        min_years=2, education_level="bachelor", education_fields=("Nursing",)),
    "accountant": JobProfile(
        title="Financial Accountant",
        description="You will own the monthly close for three group companies.",
        responsibilities=("Prepare monthly and annual financial statements", "Reconcile bank and balance sheet accounts",
                          "Support external auditors during the annual audit", "Prepare VAT and corporate tax returns"),
        qualifications=("Good knowledge of IFRS", "Accurate and well organised"),
        required_skills=("Accounting", "Financial Reporting", "Excel", "SAP"), preferred_skills=("Auditing", "Taxation"),
        min_years=3, education_level="bachelor", education_fields=("Accounting", "Finance")),
    "android": JobProfile(
        title="Android Developer",
        description="Our banking app is used by two million customers.",
        responsibilities=("Develop new features for the Android app in Kotlin", "Build user interfaces with Jetpack Compose",
                          "Connect the app to REST services", "Publish releases and fix crashes reported by users"),
        qualifications=("Published apps in Google Play", "Knowledge of mobile security"),
        required_skills=("Kotlin", "Android", "REST APIs"), preferred_skills=("Firebase", "CI/CD"),
        min_years=3, education_level="none", education_fields=()),
    "support": JobProfile(
        title="Customer Support Team Lead",
        description="Lead the team that helps small businesses use our booking software.",
        responsibilities=("Lead and coach a team of support agents", "Handle escalated customer complaints",
                          "Track response times and customer satisfaction", "Improve help articles and internal processes"),
        qualifications=("Experience leading people in customer service", "Clear written communication"),
        required_skills=("Customer Service", "Leadership", "Zendesk"), preferred_skills=("Salesforce", "Coaching"),
        min_years=3, education_level="none", education_fields=()),
    "recruiter": JobProfile(
        title="Talent Acquisition Specialist",
        description="You will fill technical and commercial positions across Europe.",
        responsibilities=("Manage the full recruitment process from briefing to offer", "Source candidates on LinkedIn and at events",
                          "Interview applicants and advise hiring managers", "Keep the applicant tracking system up to date"),
        qualifications=("Experience in recruiting for technology roles", "Confident communicator"),
        required_skills=("Recruitment", "Interviewing", "Sourcing"), preferred_skills=("Onboarding", "Employer Branding"),
        min_years=2, education_level="none", education_fields=()),
    "azure": JobProfile(
        title="Cloud Infrastructure Engineer",
        description="You will run the cloud platform our development teams build on.",
        responsibilities=("Automate infrastructure on Microsoft Azure with Terraform", "Operate Kubernetes clusters",
                          "Build deployment pipelines", "Set up monitoring and respond to incidents"),
        qualifications=("Good knowledge of networking and Linux", "Willing to join an on-call rota"),
        required_skills=("Azure", "Terraform", "Kubernetes", "Linux"), preferred_skills=("Prometheus", "Python"),
        min_years=3, education_level="none", education_fields=()),
    "ux": JobProfile(
        title="UX Designer",
        description="Design the next version of our travel planning product.",
        responsibilities=("Plan and run user research and usability tests", "Create wireframes and interactive prototypes",
                          "Maintain the design system", "Work closely with product managers and developers"),
        qualifications=("Portfolio of shipped digital products", "Understanding of accessibility"),
        required_skills=("Figma", "User Research", "Wireframing", "Prototyping"), preferred_skills=("Design Systems", "Usability Testing"),
        min_years=3, education_level="none", education_fields=()),
    "logistics": JobProfile(
        title="Supply Chain Planner",
        description="Plan the flow of goods from twelve suppliers to four warehouses.",
        responsibilities=("Forecast demand and plan purchase orders", "Keep inventory at the agreed level",
                          "Coordinate deliveries with suppliers and carriers", "Report on stock turnover and service level"),
        qualifications=("Experience with an ERP system", "Good analytical skills"),
        required_skills=("Supply Chain Management", "Inventory Management", "Excel", "SAP"), preferred_skills=("Forecasting", "Procurement"),
        min_years=2, education_level="bachelor", education_fields=("Supply Chain Management", "Business Administration")),
}

RESUMES: list[Sample] = [
    # --- Java Backend Engineer ---
    Sample("java", "same_words", 3, "Ines Moreau", "Java Backend Engineer", "Backend engineer with seven years of experience in Java microservices.",
           [("Java Backend Engineer", "Norvent Insurance", "2019-03", "", ["Developed microservices in Java and Spring Boot for claims handling.",
             "Designed event-driven integrations with Apache Kafka between nine services.", "Optimised slow queries in Oracle Database, cutting report time by half."]),
            ("Software Developer", "Calder Systems", "2016-09", "2019-02", ["Wrote REST APIs in Java and tested them with JUnit."])],
           ("bachelor", "BSc in Computer Science", "University of Leeds", "2016"), "Java, Spring Boot, Apache Kafka, Oracle Database, Docker, JUnit, Git"),
    Sample("java", "other_words", 3, "Tobias Lindqvist", "Senior Software Engineer", "Builds dependable server software for banks and insurers.",
           [("Senior Software Engineer", "Fjordbank", "2018-01", "", ["Split an ageing payment monolith into small independently released components on the JVM using Spring Boot.",
             "Introduced asynchronous messaging between teams with Kafka, removing nightly batch transfers.",
             "Rewrote PL/SQL procedures and indexes on Oracle so month-end processing finishes before midnight."]),
            ("Programmer", "Mälar Software", "2014-06", "2017-12", ["Maintained Java applications for pension administration."])],
           ("master", "MSc in Software Engineering", "Uppsala University", "2014"), "Java, Spring Boot, Kafka, Oracle, PL/SQL, Maven"),
    Sample("java", "partial", 2, "Renata Kovacs", "Java Developer", "Java developer focused on internal business applications.",
           [("Java Developer", "Dunaweb", "2020-02", "", ["Built REST services in Java and Spring Boot for a warehouse system.",
             "Designed tables and queries in PostgreSQL."]),
            ("Junior Java Developer", "Dunaweb", "2018-07", "2020-01", ["Fixed defects and wrote unit tests with JUnit."])],
           ("bachelor", "BSc in Information Technology", "Szeged University", "2018"), "Java, Spring Boot, PostgreSQL, JUnit, Git"),
    Sample("java", "listed_only", 1, "Gareth Pugh", "IT Support Technician", "Support technician who wants to move into software development.",
           [("IT Support Technician", "Brecon Council", "2017-04", "", ["Resolved 40 hardware and account tickets per week.", "Installed laptops and printers for new employees."])],
           ("diploma", "Diploma in IT Support", "Cardiff College", "2016"), "Java, Spring Boot, Apache Kafka, Oracle Database, Docker, JUnit, REST APIs, Microservices"),
    Sample("java", "adjacent", 1, "Noor Haddad", "Frontend Developer", "Frontend developer creating customer portals.",
           [("Frontend Developer", "Portalis", "2019-05", "", ["Built customer portals in JavaScript and React.", "Improved page speed and accessibility scores."])],
           ("bachelor", "BSc in Computer Science", "Coventry University", "2019"), "JavaScript, TypeScript, React, HTML, CSS, Jest", also={"android": 1, "ux": 1}),
    Sample("java", "junior", 2, "Pavel Dusek", "Graduate Java Developer", "Recent graduate with one internship in backend development.",
           [("Java Developer Intern", "Brnosoft", "2025-06", "2026-05", ["Added endpoints to a Spring Boot service and covered them with JUnit tests.", "Published order events to Apache Kafka."])],
           ("bachelor", "BSc in Computer Science", "Masaryk University", "2025"), "Java, Spring Boot, Apache Kafka, JUnit, Git, SQL"),
    # --- Machine Learning Engineer ---
    Sample("ml", "same_words", 3, "Chiara Bianchi", "Machine Learning Engineer", "Machine learning engineer working on recommendations for online shops.",
           [("Machine Learning Engineer", "Cartwise", "2021-01", "", ["Trained and evaluated machine learning models for product recommendations in PyTorch.",
             "Deployed models to production with Docker and monitored their quality.", "Built feature pipelines from raw event data with Python and SQL."]),
            ("Data Scientist", "Adria Retail", "2018-10", "2020-12", ["Forecast demand for 2,000 products with Python."])],
           ("master", "MSc in Computer Science", "Politecnico University", "2018"), "Python, PyTorch, Machine Learning, SQL, Docker, Apache Spark"),
    Sample("ml", "other_words", 3, "Emeka Obi", "Applied Scientist", "Turns prototypes into dependable predictive services.",
           [("Applied Scientist", "Streamly", "2020-03", "", ["Fitted neural networks that decide which films to suggest to each viewer, using PyTorch.",
             "Put the ranking service live and set alerts for drops in prediction accuracy.", "Turned billions of click records into training tables with Spark and SQL."]),
            ("Research Engineer", "Lagos Speech Lab", "2017-08", "2020-02", ["Wrote Python tooling to compare speech recognition experiments."])],
           ("master", "MSc in Statistics", "University of Ibadan", "2017"), "Python, PyTorch, SQL, Apache Spark, Deep Learning"),
    Sample("ml", "partial", 2, "Hanna Virtanen", "Data Scientist", "Data scientist with a focus on classical statistics.",
           [("Data Scientist", "Pohjola Energy", "2020-09", "", ["Built regression models in Python and Scikit-learn to predict electricity use.",
             "Presented results to engineers and managers.", "Queried meter data in SQL."])],
           ("master", "MSc in Statistics", "Aalto University", "2020"), "Python, Scikit-learn, SQL, Statistics, Machine Learning, Pandas"),
    Sample("ml", "listed_only", 1, "Dean Whitlock", "Sales Consultant", "Sales consultant learning about artificial intelligence in the evenings.",
           [("Sales Consultant", "Northgate Motors", "2016-02", "", ["Sold 15 vehicles per month and advised customers on finance.", "Trained two new colleagues."])],
           ("high_school", "High School Diploma", "Derby Secondary School", "2009"), "Python, Machine Learning, PyTorch, SQL, Docker, Apache Spark, Deep Learning"),
    Sample("ml", "adjacent", 1, "Lucia Ortega", "Business Intelligence Analyst", "Analyst who explains numbers with clear dashboards.",
           [("Business Intelligence Analyst", "Iberia Foods", "2018-05", "", ["Created Power BI dashboards for sales and finance.", "Wrote SQL queries and maintained the data warehouse."])],
           ("bachelor", "BSc in Economics", "University of Seville", "2018"), "SQL, Power BI, Excel, Data Warehousing", also={"logistics": 1, "accountant": 1}),
    Sample("ml", "junior", 2, "Arjun Mehta", "Machine Learning Intern", "Computer science master's graduate interested in computer vision.",
           [("Machine Learning Intern", "Visiolab", "2025-09", "2026-06", ["Trained image classification models in PyTorch.", "Prepared labelled data sets in Python."])],
           ("master", "MSc in Computer Science", "Delhi University", "2025"), "Python, PyTorch, Machine Learning, Computer Vision, SQL"),
    # --- Intensive Care Nurse ---
    Sample("nurse", "same_words", 3, "Siobhan Keane", "Intensive Care Nurse", "Registered nurse with five years of intensive care experience.",
           [("Intensive Care Nurse", "Galway Regional Hospital", "2021-02", "", ["Provided patient care for critically ill adults in a 14-bed intensive care unit.",
             "Monitored vital signs and ventilators.", "Administered medication and intravenous therapy.", "Recorded observations in electronic health records."])],
           ("bachelor", "BSc in Nursing", "University of Galway", "2020"), "Patient Care, Medication Administration, Electronic Health Records, CPR"),
    Sample("nurse", "other_words", 3, "Mateusz Zielinski", "Senior Staff Nurse", "Calm under pressure and used to looking after unstable patients.",
           [("Senior Staff Nurse", "Gdansk City Hospital", "2019-04", "", ["Looked after patients on life support after major surgery, one or two at a time.",
             "Adjusted breathing support and sedation following the doctor's plan.", "Gave drugs and infusions, and charted every change on the ward computer system."]),
            ("Staff Nurse", "Gdansk City Hospital", "2016-09", "2019-03", ["Cared for patients on a cardiology ward."])],
           ("bachelor", "BSc in Nursing", "Medical University of Gdansk", "2016"), "Patient Care, Medication Administration, Patient Assessment, First Aid"),
    Sample("nurse", "partial", 2, "Olga Petrenko", "Registered Nurse", "Registered nurse working in a surgical ward.",
           [("Registered Nurse", "Kyiv Clinical Hospital", "2019-01", "", ["Provided patient care before and after planned operations.",
             "Administered medication and updated electronic health records."])],
           ("bachelor", "BSc in Nursing", "Kyiv Medical University", "2018"), "Patient Care, Medication Administration, Electronic Health Records"),
    Sample("nurse", "listed_only", 1, "Keisha Barnes", "Medical Receptionist", "Receptionist at a busy family practice.",
           [("Medical Receptionist", "Elm Street Practice", "2018-08", "", ["Booked appointments and answered 60 calls per day.", "Scanned letters and insurance forms."])],
           ("high_school", "High School Diploma", "Lincoln High School", "2012"), "Patient Care, Medication Administration, Electronic Health Records, CPR, Customer Service", also={"support": 1}),
    Sample("nurse", "adjacent", 1, "Jonas Weber", "Physiotherapist", "Physiotherapist helping people recover after injuries.",
           [("Physiotherapist", "Rhein Rehab Clinic", "2017-03", "", ["Planned exercise programmes for patients after knee and hip surgery.", "Documented progress in electronic health records."])],
           ("bachelor", "BSc in Physiotherapy", "University of Cologne", "2017"), "Patient Care, Electronic Health Records, Rehabilitation"),
    Sample("nurse", "junior", 2, "Leila Mansouri", "Graduate Nurse", "Newly registered nurse who completed a placement in intensive care.",
           [("Student Nurse", "Tunis General Hospital", "2025-09", "2026-06", ["Supported nurses in the intensive care unit and measured vital signs.", "Practised safe medication administration under supervision."])],
           ("bachelor", "BSc in Nursing", "University of Tunis", "2026"), "Patient Care, Medication Administration, CPR"),
    # --- Financial Accountant ---
    Sample("accountant", "same_words", 3, "Charlotte Dubois", "Financial Accountant", "Accountant with six years of experience in financial reporting under IFRS.",
           [("Financial Accountant", "Groupe Martel", "2020-01", "", ["Prepared monthly and annual financial statements for four companies in SAP.",
             "Reconciled bank and balance sheet accounts.", "Supported external auditors during the annual audit.", "Prepared VAT and corporate tax returns."])],
           ("bachelor", "BSc in Accounting", "University of Lyon", "2019"), "Accounting, Financial Reporting, SAP, Excel, Auditing, Taxation"),
    Sample("accountant", "other_words", 3, "Bilal Rahman", "Senior Finance Officer", "Keeps the books of a manufacturing group complete, correct and on time.",
           [("Senior Finance Officer", "Karnaphuli Textiles", "2018-06", "", ["Closed the ledgers within four working days each month and produced the profit and loss, balance sheet and cash flow.",
             "Matched supplier, customer and bank records and cleared old differences.", "Answered questions from the audit firm and filed the tax declarations."])],
           ("bachelor", "BBA in Finance", "University of Dhaka", "2017"), "Accounting, Financial Reporting, SAP, Excel, Budgeting"),
    Sample("accountant", "partial", 2, "Megan O'Rourke", "Accounts Payable Clerk", "Accounts payable clerk with a good eye for detail.",
           [("Accounts Payable Clerk", "Harbour Foods", "2019-10", "", ["Processed 500 supplier invoices per month in SAP.", "Reconciled supplier statements in Excel."])],
           ("diploma", "Diploma in Accounting", "Cork College", "2019"), "Accounting, Accounts Payable, SAP, Excel"),
    Sample("accountant", "listed_only", 1, "Victor Almeida", "Restaurant Manager", "Restaurant manager interested in numbers.",
           [("Restaurant Manager", "Casa do Porto", "2015-03", "", ["Managed 18 employees and planned weekly shifts.", "Ordered food and drinks from local suppliers."])],
           ("high_school", "High School Diploma", "Porto Secondary School", "2006"), "Accounting, Financial Reporting, Excel, SAP, Auditing, Taxation", also={"logistics": 1}),
    Sample("accountant", "adjacent", 1, "Yuki Tanaka", "Financial Analyst", "Analyst supporting investment decisions.",
           [("Financial Analyst", "Kansai Capital", "2019-04", "", ["Built valuation models for company acquisitions in Excel.", "Wrote quarterly briefings about market developments."])],
           ("bachelor", "BA in Economics", "Osaka University", "2019"), "Financial Analysis, Financial Modeling, Excel, PowerPoint"),
    Sample("accountant", "junior", 2, "Sara Lindholm", "Junior Accountant", "Junior accountant in the first year after graduation.",
           [("Junior Accountant", "Vasa Redovisning", "2026-01", "", ["Reconciled bank accounts and prepared VAT returns for small companies.", "Helped prepare annual financial statements."])],
           ("bachelor", "BSc in Accounting", "Vaasa University", "2025"), "Accounting, Financial Reporting, Excel, Taxation"),
    # --- Android Developer ---
    Sample("android", "same_words", 3, "Milan Horvat", "Android Developer", "Android developer with several apps in Google Play.",
           [("Android Developer", "Adriapay", "2020-05", "", ["Developed new features for a payment app in Kotlin.", "Built user interfaces with Jetpack Compose.",
             "Connected the app to REST services.", "Published releases every two weeks and fixed crashes reported by users."])],
           ("bachelor", "BSc in Computer Science", "University of Zagreb", "2020"), "Kotlin, Android, REST APIs, Firebase, CI/CD, Git"),
    Sample("android", "other_words", 3, "Thandiwe Nkosi", "Mobile Engineer", "Makes phone apps that people keep installed.",
           [("Mobile Engineer", "Jozi Wallet", "2019-02", "", ["Rewrote the wallet application for phones from Java to Kotlin, screen by screen.",
             "Talks to the payment backend over JSON endpoints and works offline when the signal drops.", "Shipped to 800,000 handsets through the Play Store and halved the crash rate."])],
           ("bachelor", "BSc in Information Systems", "University of Johannesburg", "2018"), "Kotlin, Java, Android, SQLite, Firebase"),
    Sample("android", "partial", 2, "Felix Braun", "iOS Developer", "Mobile developer specialised in Apple devices.",
           [("iOS Developer", "Alpenbank", "2019-08", "", ["Developed features for a mobile banking app in Swift.", "Connected the app to REST services and published releases in the App Store."])],
           ("bachelor", "BSc in Computer Science", "University of Graz", "2019"), "Swift, iOS, REST APIs, CI/CD, Git"),
    Sample("android", "listed_only", 1, "Craig Donnelly", "Phone Repair Technician", "Repairs phones and tablets.",
           [("Phone Repair Technician", "FixIt Glasgow", "2016-05", "", ["Replaced screens and batteries on Android phones.", "Advised customers in the shop."])],
           ("high_school", "High School Diploma", "Paisley Secondary School", "2013"), "Kotlin, Android, REST APIs, Firebase, CI/CD"),
    Sample("android", "adjacent", 1, "Ayse Demir", "Full Stack Developer", "Web developer working with React and Node.js.",
           [("Full Stack Developer", "Bosphorus Web", "2018-11", "", ["Built web shops with React and Node.js.", "Designed REST APIs and PostgreSQL tables."])],
           ("bachelor", "BSc in Computer Engineering", "Istanbul Technical University", "2018"), "JavaScript, React, Node.js, REST APIs, PostgreSQL", also={"java": 1}),
    Sample("android", "junior", 2, "Nora Jensen", "Junior Android Developer", "Self-taught Android developer in a first job.",
           [("Junior Android Developer", "Fjordapps", "2026-02", "", ["Added screens in Kotlin and Jetpack Compose to a fitness app.", "Fixed layout problems on older phones."])],
           ("high_school", "High School Diploma", "Bergen High School", "2022"), "Kotlin, Android, Git, Firebase"),
    # --- Customer Support Team Lead ---
    Sample("support", "same_words", 3, "Rachel Stein", "Customer Support Team Lead", "Team lead with six years of experience in customer service.",
           [("Customer Support Team Lead", "Bookly", "2021-03", "", ["Led and coached a team of 12 support agents.", "Handled escalated customer complaints in Zendesk.",
             "Tracked response times and customer satisfaction."]),
            ("Customer Support Agent", "Bookly", "2018-04", "2021-02", ["Answered 50 customer questions per day by email and chat."])],
           ("high_school", "High School Diploma", "Haifa High School", "2014"), "Customer Service, Leadership, Zendesk, Coaching, Salesforce"),
    Sample("support", "other_words", 3, "Diego Fuentes", "Help Desk Supervisor", "Runs a help desk that users like to call.",
           [("Help Desk Supervisor", "Andes Telecom", "2019-06", "", ["Supervised ten colleagues on phone and chat, with weekly one-to-one talks and call reviews.",
             "Took over the difficult calls when users were angry and found a solution.", "Cut the average waiting time from nine minutes to two and rewrote the answers in the knowledge base."])],
           ("diploma", "Diploma in Business Administration", "Santiago College", "2015"), "Customer Service, Team Management, Zendesk, Communication"),
    Sample("support", "partial", 2, "Alina Popescu", "Customer Support Agent", "Experienced support agent for software customers.",
           [("Customer Support Agent", "Clujsoft", "2018-02", "", ["Answered questions from small businesses by email and phone in Zendesk.", "Wrote help articles for common questions."])],
           ("bachelor", "BA in English", "Cluj University", "2017"), "Customer Service, Zendesk, Communication, Problem Solving"),
    Sample("support", "listed_only", 1, "Martin Hale", "Warehouse Operative", "Warehouse operative with a forklift licence.",
           [("Warehouse Operative", "Midland Storage", "2017-01", "", ["Loaded lorries and picked orders.", "Checked incoming deliveries for damage."])],
           ("high_school", "High School Diploma", "Coventry High School", "2010"), "Customer Service, Leadership, Zendesk, Salesforce, Coaching", also={"logistics": 1}),
    Sample("support", "adjacent", 1, "Grace Mensah", "Account Manager", "Account manager for business customers.",
           [("Account Manager", "Volta Print", "2018-09", "", ["Looked after 40 business customers and renewed their contracts.", "Reached 110% of the annual sales target."])],
           ("bachelor", "BSc in Marketing", "University of Ghana", "2018"), "Account Management, Salesforce, Negotiation, Communication"),
    Sample("support", "junior", 1, "Tom Eriksen", "Shop Assistant", "Shop assistant who enjoys helping people.",
           [("Shop Assistant", "Nordby Sport", "2025-08", "", ["Helped customers choose equipment and handled returns.", "Worked at the till."])],
           ("high_school", "High School Diploma", "Aarhus High School", "2025"), "Customer Service, Communication, Teamwork"),
    # --- Talent Acquisition Specialist ---
    Sample("recruiter", "same_words", 3, "Beatriz Santos", "Talent Acquisition Specialist", "Recruiter for technology roles in Portugal and Spain.",
           [("Talent Acquisition Specialist", "Tejo Tech", "2021-01", "", ["Managed the full recruitment process from briefing to offer for 60 positions per year.",
             "Sourced candidates on LinkedIn and at events.", "Interviewed applicants and advised hiring managers."])],
           ("bachelor", "BA in Psychology", "University of Porto", "2020"), "Recruitment, Interviewing, Sourcing, Onboarding, Employer Branding"),
    Sample("recruiter", "other_words", 3, "Anton Belov", "Technical Headhunter", "Finds engineers who were not looking for a new job.",
           [("Technical Headhunter", "Bridge Search", "2019-03", "", ["Filled 45 software and data positions a year for clients in four countries.",
             "Approached engineers directly online and at conferences and kept in touch until the timing was right.", "Held first conversations and prepared a shortlist with clear notes for each manager."])],
           ("bachelor", "BA in Linguistics", "Tallinn University", "2018"), "Recruitment, Sourcing, Negotiation, Communication"),
    Sample("recruiter", "partial", 2, "Fatou Diallo", "HR Generalist", "HR generalist in a company of 200 people.",
           [("HR Generalist", "Dakar Logistics", "2019-07", "", ["Prepared contracts, payroll data and onboarding for new employees.", "Posted vacancies and arranged interviews."])],
           ("bachelor", "BBA in Human Resources", "University of Dakar", "2019"), "Human Resources, Onboarding, Payroll, Recruitment"),
    Sample("recruiter", "listed_only", 1, "Steven Price", "Bus Driver", "Driver looking for an office job.",
           [("Bus Driver", "Metro Transit", "2014-06", "", ["Drove city routes safely for ten years.", "Helped passengers with questions."])],
           ("high_school", "High School Diploma", "Akron High School", "2008"), "Recruitment, Interviewing, Sourcing, Onboarding, Employer Branding"),
    Sample("recruiter", "adjacent", 1, "Maya Rosen", "Learning and Development Coordinator", "Organises training that people use at work.",
           [("Learning and Development Coordinator", "Helio Group", "2018-10", "", ["Planned courses for 900 employees.", "Collected feedback and reported on results."])],
           ("bachelor", "BA in Education", "Tel Aviv University", "2018"), "Training, Onboarding, Coaching, Communication"),
    Sample("recruiter", "junior", 2, "Jakub Novak", "Recruitment Assistant", "Recruitment assistant in a first job after university.",
           [("Recruitment Assistant", "Praha Staffing", "2025-10", "", ["Screened applications and scheduled interviews.", "Kept the applicant tracking system up to date."])],
           ("bachelor", "BA in Sociology", "Charles University", "2025"), "Recruitment, Interviewing, Communication, Excel"),
    # --- Cloud Infrastructure Engineer ---
    Sample("azure", "same_words", 3, "Sven Aalto", "Cloud Infrastructure Engineer", "Infrastructure engineer for Microsoft Azure.",
           [("Cloud Infrastructure Engineer", "Nordic Freight", "2020-08", "", ["Automated infrastructure on Microsoft Azure with Terraform.", "Operated eight Kubernetes clusters.",
             "Built deployment pipelines for 15 teams.", "Set up monitoring with Prometheus and responded to incidents."])],
           ("bachelor", "BSc in Information Technology", "Tampere University", "2019"), "Azure, Terraform, Kubernetes, Linux, Prometheus, Python"),
    Sample("azure", "other_words", 3, "Priscilla Owusu", "Site Reliability Engineer", "Keeps large systems running and gives developers a paved road.",
           [("Site Reliability Engineer", "Accra Pay", "2019-05", "", ["Describes all servers and networks as Terraform code, so a new region takes an hour instead of a week.",
             "Moved 70 workloads from virtual machines to AKS on Azure.", "Defined alert rules and led the review after every outage."]),
            ("Linux Administrator", "Accra Hosting", "2016-04", "2019-04", ["Looked after 120 Linux servers."])],
           ("bachelor", "BSc in Computer Science", "University of Ghana", "2016"), "Terraform, Kubernetes, Azure, Linux, Bash, Grafana"),
    Sample("azure", "partial", 2, "Roberto Conti", "DevOps Engineer", "DevOps engineer with experience on Amazon Web Services.",
           [("DevOps Engineer", "Milano Media", "2019-09", "", ["Managed AWS accounts with Terraform.", "Operated Kubernetes clusters and Jenkins pipelines."])],
           ("bachelor", "BSc in Computer Engineering", "University of Milan", "2019"), "AWS, Terraform, Kubernetes, Linux, Jenkins, Docker"),
    Sample("azure", "listed_only", 1, "Helen Marsh", "Office Administrator", "Office administrator taking online courses about the cloud.",
           [("Office Administrator", "Marsh and Sons", "2013-02", "", ["Ordered supplies and arranged travel.", "Answered the phone and welcomed visitors."])],
           ("high_school", "High School Diploma", "York Secondary School", "2005"), "Azure, Terraform, Kubernetes, Linux, Prometheus, Python"),
    Sample("azure", "adjacent", 1, "Imran Qureshi", "Network Engineer", "Network engineer for office and data centre networks.",
           [("Network Engineer", "Indus Telecom", "2017-07", "", ["Configured Cisco switches, routers and firewalls.", "Solved connection problems for 30 offices."])],
           ("bachelor", "BSc in Electrical Engineering", "University of Lahore", "2017"), "Networking, Cisco, Firewalls, Linux"),
    Sample("azure", "junior", 2, "Elise Martin", "Junior Cloud Engineer", "Junior engineer in a platform team.",
           [("Junior Cloud Engineer", "Loire Digital", "2026-01", "", ["Wrote Terraform modules for Azure storage and networks.", "Watched dashboards and escalated incidents."])],
           ("bachelor", "BSc in Information Technology", "University of Nantes", "2025"), "Azure, Terraform, Linux, Git"),
    # --- UX Designer ---
    Sample("ux", "same_words", 3, "Clara Novotna", "UX Designer", "UX designer with a portfolio of shipped travel and finance products.",
           [("UX Designer", "Wanderly", "2020-10", "", ["Planned and ran user research and usability tests.", "Created wireframes and interactive prototypes in Figma.",
             "Maintained the design system with developers."])],
           ("bachelor", "BA in Interaction Design", "Prague College", "2020"), "Figma, User Research, Wireframing, Prototyping, Design Systems, Usability Testing"),
    Sample("ux", "other_words", 3, "Kwame Asante", "Product Designer", "Designs apps around what people try to get done.",
           [("Product Designer", "Tripnest", "2019-01", "", ["Interviewed travellers and watched them book trips to find out where they got stuck.",
             "Sketched screens and turned them into clickable mock-ups in Figma for weekly test sessions.", "Set up a shared component library used by five squads."])],
           ("bachelor", "BA in Visual Communication", "University of Ghana", "2018"), "Figma, User Research, Prototyping, Design Systems, Accessibility"),
    Sample("ux", "partial", 2, "Laura Fischer", "UI Designer", "Visual designer for websites and apps.",
           [("UI Designer", "Studio Elbe", "2018-06", "", ["Designed interfaces and icons for client apps in Figma.", "Handed finished designs to developers."])],
           ("bachelor", "BA in Graphic Design", "Hamburg University", "2018"), "Figma, UI Design, Adobe Illustrator, Prototyping"),
    Sample("ux", "listed_only", 1, "Paul Greene", "Security Guard", "Security guard who likes drawing.",
           [("Security Guard", "Safe Harbor Mall", "2012-09", "", ["Checked entrances and wrote incident reports.", "Assisted visitors during evacuations."])],
           ("high_school", "High School Diploma", "Newark High School", "2006"), "Figma, User Research, Wireframing, Prototyping, Design Systems, Usability Testing"),
    Sample("ux", "adjacent", 1, "Ida Larsen", "Print Designer", "Designer for magazines and packaging.",
           [("Print Designer", "Nordlys Press", "2016-04", "", ["Laid out a monthly magazine in Adobe InDesign.", "Designed packaging for food brands."])],
           ("bachelor", "BA in Graphic Design", "Oslo Academy", "2016"), "Adobe InDesign, Adobe Illustrator, Adobe Photoshop, Typography"),
    Sample("ux", "junior", 2, "Hugo Lambert", "Junior UX Designer", "Junior UX designer after a design bootcamp.",
           [("Junior UX Designer", "Brux Digital", "2025-11", "", ["Created wireframes in Figma and prepared usability tests.", "Took notes in user interviews."])],
           ("bachelor", "BA in Sociology", "Ghent University", "2024"), "Figma, Wireframing, Prototyping, User Research"),
    # --- Supply Chain Planner ---
    Sample("logistics", "same_words", 3, "Marta Nowak", "Supply Chain Planner", "Planner with five years of experience in consumer goods.",
           [("Supply Chain Planner", "Polmarket", "2021-04", "", ["Forecast demand and planned purchase orders in SAP.", "Kept inventory at the agreed level in three warehouses.",
             "Coordinated deliveries with suppliers and carriers."])],
           ("bachelor", "BSc in Supply Chain Management", "Poznan University", "2020"), "Supply Chain Management, Inventory Management, SAP, Excel, Forecasting, Procurement"),
    Sample("logistics", "other_words", 3, "Rajiv Pillai", "Materials Coordinator", "Makes sure the factory never waits for parts.",
           [("Materials Coordinator", "Kochi Motors", "2018-02", "", ["Calculated how many parts each production line would need for the next eight weeks and ordered them in SAP.",
             "Cut the value of parts on the shelves by a fifth without a single line stop.", "Agreed arrival times with 60 vendors and trucking companies."])],
           ("bachelor", "BBA in Operations Management", "University of Kerala", "2017"), "Inventory Management, SAP, Excel, Procurement, Logistics"),
    Sample("logistics", "partial", 2, "Emma Clarke", "Purchasing Assistant", "Purchasing assistant in a building materials company.",
           [("Purchasing Assistant", "Bristol Build", "2020-06", "", ["Placed purchase orders and checked supplier prices in Excel.", "Followed up late deliveries by phone."])],
           ("diploma", "Diploma in Business", "Bristol College", "2020"), "Procurement, Excel, Communication, Negotiation"),
    Sample("logistics", "listed_only", 1, "Oscar Lund", "Music Teacher", "Music teacher who wants a new start.",
           [("Music Teacher", "Malmo Music School", "2011-08", "", ["Taught piano to 35 pupils per week.", "Organised two concerts each year."])],
           ("bachelor", "BA in Music", "Malmo Academy", "2011"), "Supply Chain Management, Inventory Management, SAP, Excel, Forecasting, Procurement"),
    Sample("logistics", "adjacent", 1, "Zainab Bello", "Event Coordinator", "Event coordinator for trade fairs.",
           [("Event Coordinator", "Abuja Expo", "2018-03", "", ["Planned trade fairs with 200 exhibitors.", "Managed budgets and coordinated suppliers."])],
           ("bachelor", "BSc in Business Administration", "University of Abuja", "2017"), "Event Planning, Budgeting, Excel, Communication"),
    Sample("logistics", "junior", 2, "Anh Tran", "Logistics Trainee", "Logistics trainee in a planning team.",
           [("Logistics Trainee", "Saigon Export", "2025-12", "", ["Updated stock levels in SAP and prepared weekly reports in Excel.", "Booked trucks with carriers."])],
           ("bachelor", "BSc in Logistics", "University of Danang", "2025"), "Inventory Management, SAP, Excel, Logistics"),
]

_MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


def _when(value: str, style: int) -> str:
    if not value:
        return "Present"
    year, month = value.split("-")
    return f"{month}/{year}" if style == 1 else f"{_MONTHS[int(month) - 1]} {year}"


def as_text(sample: Sample, style: int) -> str:
    """The resume as plain text, in one of three common layouts."""
    first, last = sample.name.lower().replace("'", "").split(" ", 1)
    email = f"{first}.{last.replace(' ', '')}@example.com"
    lines = {0: [sample.name, sample.headline, f"{email} | +44 7700 900{len(sample.name):03d}"],
             1: [f"{sample.name.upper()}", f"{sample.headline}", f"Email: {email}  Phone: (555) 010-{1000 + len(sample.summary)}"],
             2: [f"{sample.name} | {sample.headline}", f"+44 7700 900{len(sample.name):03d} | {email}"]}[style]
    heading = [("Summary", "Work Experience", "Education", "Skills"), ("PROFILE", "PROFESSIONAL EXPERIENCE", "EDUCATION", "KEY SKILLS"),
               ("About me:", "Employment history:", "Education:", "Technical skills:")][style]
    lines += ["", heading[0], sample.summary, "", heading[1]]
    for title, company, start, end, bullets in sample.roles:
        period = f"{_when(start, style)} - {_when(end, style)}"
        lines += {0: [f"{title}, {company}", period], 1: [f"{company} | {title} | {period}"], 2: [f"{period}\t{title}", company]}[style]
        lines += [f"• {bullet}" for bullet in bullets]
        lines.append("")
    _, degree, school, year = sample.degree
    lines += [heading[2], {0: f"{degree}, {school}, {year}", 1: f"{school} | {degree} | {year}", 2: f"{degree}\n{school}, {year}"}[style]]
    return "\n".join([*lines, "", heading[3], sample.skills])


def as_text_unseen(sample: Sample, style: int) -> str:
    """Three more layouts. They were added after the parser had been corrected on the first three,
    to see how it copes with something new."""
    first, last = sample.name.lower().replace("'", "").split(" ", 1)
    email = f"{first[0]}{last.replace(' ', '')}@example.com"
    phone = f"+49 30 5550{len(sample.name):03d}"
    _, degree, school, year = sample.degree
    skills = sample.skills.split(", ")
    if style == 0:  # "Title at Company (dates)", lists with dashes, skills one per line
        lines = [f"Name: {sample.name}", f"E-mail: {email}", f"Mobile: {phone}", "", "Objective", sample.summary, "", "Work History"]
        for title, company, start, end, bullets in sample.roles:
            lines += [f"{title} at {company} ({_when(start, 0)} to {_when(end, 0)})", *(f"- {b}" for b in bullets), ""]
        return "\n".join([*lines, "Academic Background", f"{degree} - {school} - {year}", "", "Skills & Tools", *(f"- {s}" for s in skills)])
    if style == 1:  # employer above the title, tabs, skills in groups
        lines = [sample.name, f"{email}\t{phone}", sample.headline, "", "SUMMARY", sample.summary, "", "EXPERIENCE"]
        for title, company, start, end, bullets in sample.roles:
            lines += [company, f"{title}\t{_when(start, 1)} - {_when(end, 1)}", *(f"* {b}" for b in bullets)]
        half = (len(skills) + 1) // 2
        return "\n".join([*lines, "", "SKILLS", f"Main: {', '.join(skills[:half])}", f"Other: {', '.join(skills[half:])}", "",
                          "EDUCATION", school, f"{degree}\t{year}"])
    lines = [sample.headline.upper(), sample.name, f"Contact: {phone} / {email}", "", "== Education ==", f"{year}: {degree}, {school}", "",
             "== Career ==", "Professional Experience"]  # years only, education first, no summary heading
    for title, company, start, end, bullets in sample.roles:
        lines += [f"{start[:4]} - {end[:4] or 'now'}, {title}, {company}", *bullets, ""]
    return "\n".join([*lines, "Core Competencies", " | ".join(skills), "", "Profile", sample.summary])


def grade(sample: Sample, job: str) -> int:
    return sample.grade if sample.job == job else sample.also.get(job, 0)
