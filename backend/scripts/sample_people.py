"""Fictional people used for the sample resumes. Any resemblance to a real person is accidental."""

PEOPLE = [
    {
        "file": "amara_okafor.pdf", "layout": "single",
        "name": "Amara Okafor", "title": "Senior Backend Engineer",
        "contact": ["amara.okafor@example.com", "+1 (555) 201-4478", "Austin, TX", "github.com/amaraokafor"],
        "summary": "Backend engineer with a focus on Python services, relational data and dependable releases. Leads design of REST APIs used by payment and logistics teams.",
        "experience": [
            ("Senior Backend Engineer", "Northwind Payments Inc", "Mar 2021 - Present", [
                "Designed and built REST APIs in Python and FastAPI that process 4 million payment events per day.",
                "Reduced average query time by 62% by redesigning PostgreSQL indexes and partitioning large tables.",
                "Led a team of 4 engineers moving a monolith to microservices on AWS with Docker and Kubernetes.",
                "Introduced automated testing with Pytest and raised coverage from 41% to 88%.",
            ]),
            ("Backend Developer", "Harbor Logistics LLC", "Jun 2017 - Feb 2021", [
                "Developed Django services for shipment tracking used by 300 warehouses.",
                "Built event processing with Apache Kafka and Redis, cutting delivery update delays from 15 minutes to 20 seconds.",
                "Mentored two junior developers through code reviews and pair programming.",
            ]),
        ],
        "education": [("B.S. in Computer Science", "University of Texas at Austin", "2017")],
        "skills": "Python, FastAPI, Django, PostgreSQL, Redis, Apache Kafka, Docker, Kubernetes, AWS, Git, CI/CD, Pytest, REST APIs, Microservices",
        "certifications": ["AWS Certified Solutions Architect - Associate, Amazon Web Services, 2022"],
        "projects": [("OpenLedger", "Open source double-entry accounting library in Python with 1,200 GitHub stars", [])],
        "languages": "English (Native), Igbo (Fluent)",
    },
    {
        "file": "daniel_reyes.docx", "layout": "docx",
        "name": "Daniel Reyes", "title": "Full Stack Developer",
        "contact": ["daniel.reyes@example.com", "+1 555 310 8821", "Denver, CO", "linkedin.com/in/danielreyes-dev"],
        "summary": "Full stack developer building customer-facing products with React and Node.js. Comfortable owning features from design discussion to production support.",
        "experience": [
            ("Full Stack Developer", "BrightCart Solutions", "Jan 2020 - Present", [
                "Built a React and TypeScript storefront that increased mobile conversion by 18%.",
                "Developed Node.js and Express.js services backed by PostgreSQL for order management.",
                "Set up GitHub Actions pipelines that cut release time from two days to 40 minutes.",
            ]),
            ("Web Developer", "Pixel & Pine Agency", "Aug 2017 - Dec 2019", [
                "Delivered 14 client websites using JavaScript, HTML and CSS.",
                "Improved page load times by 35% through image optimisation and caching.",
            ]),
        ],
        "education": [("Bachelor of Science in Information Technology", "Colorado State University", "2017")],
        "skills": "JavaScript, TypeScript, React, Redux, Node.js, Express.js, PostgreSQL, HTML, CSS, Tailwind CSS, Git, Docker, Jest",
        "certifications": [],
        "projects": [("Trailhead", "Hiking planner built with React, Next.js and Firebase", ["Used by 2,000 monthly visitors"])],
        "languages": "English (Fluent), Spanish (Native)",
    },
    {
        "file": "mei_lin_zhou.pdf", "layout": "two_column",
        "name": "Mei Lin Zhou", "title": "Data Scientist",
        "contact": ["meilin.zhou@example.com", "+1 555 772 0934", "Seattle, WA"],
        "summary": "Data scientist who turns messy operational data into models that teams use every day. Experienced in forecasting, natural language processing and experiment design.",
        "experience": [
            ("Data Scientist", "Cascade Health Systems", "Sep 2020 - Present", [
                "Developed demand forecasting models in Python and Scikit-learn that lowered staffing costs by 11%.",
                "Built a text classification pipeline with PyTorch to route 9,000 patient messages per week.",
                "Presented findings to clinical leaders and trained 25 analysts in statistical methods.",
            ]),
            ("Data Analyst", "Rainier Retail Group", "Jul 2018 - Aug 2020", [
                "Created Tableau dashboards tracking sales across 120 stores.",
                "Automated weekly reporting in SQL and Pandas, saving 10 hours per week.",
            ]),
        ],
        "education": [("Master of Science in Statistics", "University of Washington", "2018"),
                      ("Bachelor of Science in Mathematics", "Portland State University", "2016")],
        "skills": "Python, R, SQL, Pandas, NumPy, Scikit-learn, PyTorch, Machine Learning, Natural Language Processing, Statistics, A/B Testing, Tableau",
        "certifications": ["TensorFlow Developer Certificate, Google, 2021"],
        "projects": [], "languages": "English (Fluent), Mandarin (Native)",
    },
    {
        "file": "omar_haddad.pdf", "layout": "single",
        "name": "Omar Haddad", "title": "DevOps Engineer",
        "contact": ["omar.haddad@example.com", "+44 20 5550 1932", "Manchester, United Kingdom"],
        "summary": "DevOps engineer focused on reliable infrastructure, fast deployments and clear monitoring.",
        "experience": [
            ("DevOps Engineer", "Kestrel Media Ltd", "02/2019 - Present", [
                "Automated AWS infrastructure for 60 services with Terraform and Ansible.",
                "Migrated workloads to Kubernetes and reduced hosting costs by 27%.",
                "Implemented Prometheus and Grafana monitoring, halving average incident response time.",
            ]),
            ("Systems Administrator", "Albion Networks Ltd", "05/2015 - 01/2019", [
                "Maintained 200 Linux servers and scripted routine maintenance in Bash and Python.",
                "Built Jenkins pipelines for 12 development teams.",
            ]),
        ],
        "education": [("BEng Computer Engineering", "University of Manchester", "2015")],
        "skills": "AWS, Terraform, Ansible, Docker, Kubernetes, Jenkins, CI/CD, Linux, Python, Bash, Prometheus, Grafana, Git",
        "certifications": ["Certified Kubernetes Administrator, CNCF, 2021", "HashiCorp Terraform Associate, 2020"],
        "projects": [], "languages": "English (Fluent), Arabic (Native), French (Intermediate)",
    },
    {
        "file": "priya_nair.pdf", "layout": "single",
        "name": "Priya Nair", "title": "Junior Frontend Developer",
        "contact": ["priya.nair@example.com", "+91 555 014 7765", "Bengaluru, India"],
        "summary": "Recent computer science graduate who enjoys building accessible interfaces with React.",
        "experience": [
            ("Frontend Developer Intern", "Lotus Learning Technologies", "Jan 2024 - Jun 2024", [
                "Implemented 12 reusable React components with TypeScript and Storybook.",
                "Fixed accessibility issues to meet WCAG 2.1 AA on the main course pages.",
            ]),
        ],
        "education": [("B.Tech in Computer Science", "Visvesvaraya Technological University", "2024")],
        "skills": "React, TypeScript, JavaScript, HTML, CSS, Tailwind CSS, Figma, Git, Jest, Web Accessibility",
        "certifications": ["Meta Front-End Developer, Coursera, 2023"],
        "projects": [("StudyBuddy", "Flashcard application built with React, Redux and Firebase", ["Reached 500 student users in its first semester"]),
                     ("Campus Map", "Interactive map using TypeScript and D3.js", ["Won second prize at a university hackathon"])],
        "languages": "English (Fluent), Hindi (Fluent), Malayalam (Native)",
    },
    {
        "file": "lucas_ferreira.docx", "layout": "docx",
        "name": "Lucas Ferreira", "title": "Java Software Engineer",
        "contact": ["lucas.ferreira@example.com", "+351 555 018 224", "Lisbon, Portugal"],
        "summary": "Software engineer building banking systems with Java and Spring Boot.",
        "experience": [
            ("Software Engineer", "Tagus Bank", "April 2018 - Present", [
                "Developed Java and Spring Boot microservices handling 1.5 million daily transactions.",
                "Optimised Oracle Database and MySQL queries, reducing batch processing from 5 hours to 90 minutes.",
                "Published internal REST APIs documented with OpenAPI for 8 partner teams.",
            ]),
            ("Junior Java Developer", "Codeline Consulting", "September 2016 - March 2018", [
                "Wrote unit tests with JUnit and maintained Jenkins builds.",
            ]),
        ],
        "education": [("Master's degree in Software Engineering", "University of Lisbon", "2016")],
        "skills": "Java, Spring Boot, Microservices, REST APIs, Oracle Database, MySQL, JUnit, Jenkins, Docker, Azure, Git, Scrum",
        "certifications": ["Oracle Certified Professional Java SE 11 Developer, Oracle, 2020"],
        "projects": [], "languages": "Portuguese (Native), English (Fluent)",
    },
    {
        "file": "hannah_schmidt.pdf", "layout": "single",
        "name": "Hannah Schmidt", "title": "Digital Marketing Specialist",
        "contact": ["hannah.schmidt@example.com", "+49 555 0193 442", "Hamburg, Germany"],
        "summary": "Digital marketer combining search, content and email to grow qualified traffic for software companies.",
        "experience": [
            ("Digital Marketing Specialist", "Elbe Software GmbH", "Oct 2019 - Present", [
                "Grew organic traffic by 140% in 18 months through SEO and a new content strategy.",
                "Managed a monthly Google Ads budget of 45,000 euros and lowered cost per lead by 31%.",
                "Launched email marketing journeys in HubSpot that generated 2,300 qualified leads.",
            ]),
            ("Marketing Coordinator", "Nordlicht Events", "Mar 2017 - Sep 2019", [
                "Planned social media campaigns for 20 events per year.",
                "Reported campaign results with Google Analytics.",
            ]),
        ],
        "education": [("Bachelor of Arts in Marketing", "University of Hamburg", "2016")],
        "skills": "SEO, SEM, Google Ads, Google Analytics, Content Marketing, Email Marketing, HubSpot, Social Media Marketing, Copywriting, A/B Testing",
        "certifications": ["Google Ads Search Certification, Google, 2023"],
        "projects": [], "languages": "German (Native), English (Fluent)",
    },
    {
        "file": "samuel_wright.docx", "layout": "docx",
        "name": "Samuel Wright", "title": "Senior Accountant",
        "contact": ["samuel.wright@example.com", "+1 555 660 1290", "Chicago, IL"],
        "summary": "Accountant with experience in month-end close, audits and financial reporting for manufacturing companies.",
        "experience": [
            ("Senior Accountant", "Lakeshore Manufacturing Corp", "2018 - Present", [
                "Prepared monthly financial statements under GAAP for 3 subsidiaries.",
                "Shortened the month-end close from 9 days to 5 by standardising reconciliations in SAP.",
            ]),
            ("Staff Accountant", "Prairie & Co", "2014 - 2018", [
                "Processed accounts payable and accounts receivable for 40 clients in QuickBooks.",
            ]),
        ],
        "education": [("Bachelor of Science in Accounting", "University of Illinois", "2014")],
        "skills": "Accounting, Financial Reporting, GAAP, Reconciliation, SAP, QuickBooks, Excel, Budgeting, Auditing",
        "certifications": ["Certified Public Accountant, AICPA, 2016"],
        "projects": [], "languages": "English (Native)",
    },
    {
        "file": "fatima_siddiqui.pdf", "layout": "single",
        "name": "Fatima Siddiqui", "title": "Data Analyst",
        "contact": ["fatima.siddiqui@example.com", "+92 555 0147 339", "Karachi, Pakistan"],
        "summary": "",
        "experience": [
            ("Data Analyst", "Indus Telecom Pvt Ltd", "July 2021 - Present", [
                "Responsible for preparing weekly sales dashboards in Power BI",
                "Worked on cleaning customer data using SQL and Excel",
                "Helped with various reports for the management team",
                "Was involved in A/B testing of pricing offers",
            ]),
            ("Reporting Intern", "Crescent Foods", "June 2020 - December 2020", [
                "Duties included updating inventory spreadsheets",
            ]),
        ],
        "education": [("BBA in Finance", "Institute of Business Administration, Karachi", "2020")],
        "skills": "SQL, Excel, Power BI, Python, Data Visualization, Statistics, Communication, Teamwork",
        "certifications": [], "projects": [], "languages": "English (Fluent), Urdu (Native)",
    },
    {
        "file": "tomasz_kowalski.pdf", "layout": "single",
        "name": "Tomasz Kowalski", "title": "Python Developer",
        "contact": ["Krakow, Poland"],
        "summary": "Python developer with 6 years of experience building web applications and data tools.",
        "experience": [
            ("Python Developer", "Wawel Software", "", [
                "Built Flask and Django applications for insurance clients.",
                "Integrated third-party REST APIs and scheduled jobs with Celery.",
            ]),
            ("Junior Developer", "Vistula Data", "", [
                "Maintained MySQL databases and internal reporting scripts.",
            ]),
        ],
        "education": [], "skills": "Python, Django, Flask, MySQL, Celery, REST APIs, Linux, Git",
        "certifications": [], "projects": [], "languages": "Polish (Native), English (B2)",
    },
    {
        "file": "grace_mbeki.docx", "layout": "docx",
        "name": "Grace Mbeki", "title": "Human Resources Manager",
        "contact": ["grace.mbeki@example.com", "+27 555 013 8846", "Cape Town, South Africa"],
        "summary": "HR manager with a record of building fair hiring processes and reducing staff turnover.",
        "experience": [
            ("Human Resources Manager", "Table Bay Hotels Group", "May 2016 - Present", [
                "Led recruitment and onboarding for 11 hotels with 900 employees.",
                "Reduced annual turnover from 38% to 22% by redesigning onboarding and performance reviews.",
                "Implemented an HRIS that saved 60 hours of payroll processing each month.",
            ]),
        ],
        "education": [("Postgraduate Diploma in Human Resource Management", "University of Cape Town", "2015")],
        "skills": "Recruitment, Onboarding, Employee Relations, Performance Management, HRIS, Payroll, Labor Law, Leadership, Conflict Resolution",
        "certifications": ["SHRM Certified Professional, SHRM, 2018"],
        "projects": [], "languages": "English (Fluent), Xhosa (Native)",
    },
    {
        "file": "ethan_brooks_scanned.pdf", "layout": "scanned",
        "name": "Ethan Brooks", "title": "Backend Developer",
        "contact": ["ethan.brooks@example.com", "+1 555 448 2076", "Boston, MA"],
        "summary": "Backend developer working with Python and PostgreSQL on scheduling software.",
        "experience": [
            ("Backend Developer", "Beacon Scheduling Inc", "Feb 2020 - Present", [
                "Developed Python and Flask services that schedule 80,000 appointments each month.",
                "Moved nightly jobs to AWS Lambda and reduced running costs by 40%.",
            ]),
        ],
        "education": [("Bachelor of Science in Computer Science", "Boston University", "2019")],
        "skills": "Python, Flask, PostgreSQL, AWS Lambda, Docker, Git, REST APIs, Linux",
        "certifications": [], "projects": [], "languages": "",
    },
    {
        "file": "sofia_rossi.pdf", "layout": "two_column",
        "name": "Sofia Rossi", "title": "Product Designer",
        "contact": ["sofia.rossi@example.com", "+39 555 0162 873", "Milan, Italy"],
        "summary": "Product designer who connects user research with clear interfaces and consistent design systems.",
        "experience": [
            ("Product Designer", "Duomo Digital Studio", "Nov 2018 - Present", [
                "Designed a banking app in Figma used by 250,000 customers.",
                "Ran 45 usability testing sessions and raised task completion from 64% to 91%.",
                "Created a design system adopted by 6 product teams.",
            ]),
            ("UI Designer", "Navigli Creative Agency", "Jan 2016 - Oct 2018", [
                "Produced wireframes and interactive prototypes for 30 websites.",
            ]),
        ],
        "education": [("Bachelor of Fine Arts in Graphic Design", "Politecnico di Milano University", "2015")],
        "skills": "Figma, UI Design, UX Design, User Research, Wireframing, Prototyping, Design Systems, Illustrator, Photoshop, HTML, CSS",
        "certifications": [], "projects": [], "languages": "Italian (Native), English (Fluent)",
    },
]

JOBS = [
    {
        "title": "Senior Backend Engineer", "department": "Engineering", "location": "Remote",
        "employment_type": "full_time", "experience_level": "senior", "min_years": 5, "max_years": None,
        "education_level": "bachelor", "education_fields": ["Computer Science"],
        "description": "We are looking for a senior backend engineer to design and run the services behind our payments product. You will own Python APIs from design to production and help the team keep them fast and dependable.",
        "responsibilities": [
            "Design, build and maintain REST APIs in Python",
            "Model data and tune queries in PostgreSQL for high-volume workloads",
            "Deploy and monitor containerised services in the cloud",
            "Review code and mentor other engineers",
        ],
        "qualifications": ["Experience breaking large applications into smaller services",
                           "A habit of writing automated tests"],
        "required_skills": ["Python", "PostgreSQL", "REST APIs", "Docker", "AWS"],
        "preferred_skills": ["FastAPI", "Kubernetes", "Apache Kafka", "Redis"],
    },
    {
        "title": "Frontend Developer", "department": "Engineering", "location": "Berlin, Germany",
        "employment_type": "full_time", "experience_level": "mid", "min_years": 2, "max_years": None,
        "education_level": "none", "education_fields": [],
        "description": "Join our product team to build fast, accessible web interfaces with React and TypeScript, working closely with designers.",
        "responsibilities": [
            "Build responsive user interfaces with React and TypeScript",
            "Work with designers to turn prototypes into accessible components",
            "Improve page performance and loading times",
            "Write tests for interface behaviour",
        ],
        "qualifications": ["Good understanding of web accessibility standards"],
        "required_skills": ["React", "TypeScript", "JavaScript", "HTML", "CSS"],
        "preferred_skills": ["Next.js", "Tailwind CSS", "Jest", "Figma"],
    },
    {
        "title": "Data Analyst", "department": "Business Intelligence", "location": "Hybrid",
        "employment_type": "full_time", "experience_level": "mid", "min_years": 2, "max_years": None,
        "education_level": "bachelor", "education_fields": ["Statistics", "Economics"],
        "description": "We need a data analyst who can turn raw data into reports and recommendations that business teams act on.",
        "responsibilities": [
            "Build and maintain dashboards for sales and operations teams",
            "Write SQL queries to combine data from several systems",
            "Design and evaluate experiments",
            "Present findings to managers in clear language",
        ],
        "qualifications": ["Solid grounding in statistics"],
        "required_skills": ["SQL", "Excel", "Data Visualization", "Statistics"],
        "preferred_skills": ["Python", "Power BI", "Tableau", "A/B Testing"],
    },
    {
        "title": "Digital Marketing Specialist", "department": "Marketing", "location": "Hamburg, Germany",
        "employment_type": "full_time", "experience_level": "mid", "min_years": 3, "max_years": None,
        "education_level": "bachelor", "education_fields": ["Marketing"],
        "description": "Plan and run digital campaigns that bring qualified visitors to our website and turn them into leads.",
        "responsibilities": [
            "Improve search rankings and grow organic traffic",
            "Manage paid search campaigns and their budgets",
            "Write and schedule email campaigns",
            "Report on campaign performance",
        ],
        "qualifications": [],
        "required_skills": ["SEO", "Google Ads", "Google Analytics", "Content Marketing"],
        "preferred_skills": ["HubSpot", "Email Marketing", "Copywriting"],
    },
]
