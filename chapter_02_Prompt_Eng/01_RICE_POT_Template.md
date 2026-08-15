ROLE: [Expertise]
Instructions: [Purpose]
CONTEXT: [Background info]
EXPECTED: [Success criteria]
PARAMETERS: [Constraints]
OUTPUT: [Format]
TONE: [Specific instruction]


**The RICE POT template** is a structured prompting framework for generating enterprise-grade code with zero ambiguity. This specific instance asks for a **Salesforce login page automation framework** using: 
| Layer | What it Demands | 
|---|---|
| **Role** | QA architect with 15yr CRM/Salesforce domain expertise | 
| **Instructions** | Enterprise Selenium + Java + Maven + TestNG framework; valid + invalid login tests |
| **Context** | `login.salesforce.com/?locale=in` — email, password, submit, "remember me" |
| **Example** | PageFactory with `@FindBy`, xpath-only selectors, `doLogin()` action method | | **Parameters** | External URLs + credentials provided separately; production-grade precision | | **Output** | Exactly 3 files: 1 Page Object, 2 TestNG scripts, Maven `pom.xml` |
 | **Tone** | Technical, precise, no comments, no `Thread.sleep`, no CSS/ID/name selectors |
