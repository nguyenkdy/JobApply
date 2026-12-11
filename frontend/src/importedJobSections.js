// For imported English postings whose source flattened several sections into one
// paragraph. Each anchor starts a new section at the original text, in source order.
// An empty first anchor sets the section for the beginning of a field.
export const importedJobSections = new Map(Object.entries({
  'Java Developer': {
    opening: "Role: Java Developer Duration: 12 months",
    description: [['Duration:', 'work']],
  },
  'Software Engineer II - JPMorgan Chase': {
    opening: "You're ready to gain the skills and experience needed to gro",
    description: [['Job Responsibilities', 'duties']],
    requirements: [
      ['Preferred Qualifications', 'preferred'], ['Chase is a leading', 'company'],
      ['We recognize that our people', 'policy'], ['The health and safety', 'policy'],
      ['We offer a competitive', 'benefits'], ['Equal Opportunity Employer', 'policy'],
      ['Base Pay', 'benefits'],
    ],
  },
  'Application Software Engineering V': {
    opening: "Primary Location: Melbourne, Florida",
    description: [['', 'work'], ['V-Soft Consulting is currently hiring', 'description']],
    requirements: [
      ['Desired', 'preferred'], ['Knowledge, Skills And Abilities', 'requirements'],
      ['What Youll Do', 'duties'], ['Interested?', 'application'],
      ['V-Soft Consulting Group is recognized', 'company'], ['As a valued V-Soft Consultant', 'benefits'],
      ['V-Soft is partnered', 'company'], ['V-Soft Consulting provides equal employment', 'policy'],
      ['For more information', 'application'], ['#Jobs', 'other'],
    ],
  },
  'Software Engineering Manager': {
    opening: "Purpose StatementThe Software Engineering Manager will be re",
    description: [
      ['This leader should have', 'requirements'], ['The position will oversee', 'duties'],
      ['This person should be experienced', 'requirements'], ['Essential Functions', 'duties'],
      ['Reasonable accommodations', 'policy'], ['Responsibility to analyze', 'duties'],
      ['Skills and Abilities', 'requirements'],
    ],
    requirements: [['Experience with waterfall', 'preferred'], ['Knowledge of common', 'requirements']],
  },
  'Principal Cloud Software Engineer': {
    opening: "Who We Are",
    description: [['', 'company'], ['About This Role', 'description'], ['Key Responsibilities', 'duties']],
    requirements: [
      ['Lead and direct the work', 'duties'], ['Demonstrates strong problem', 'requirements'],
      ['#engineering', 'other'], ['OUR REWARDS', 'benefits'], ['At AFS, we offer a hybrid', 'work'],
      ['AFS is committed', 'policy'],
    ],
  },
  "Senior Software Engineer - O'Reilly Auto Parts": {
    opening: "A Senior Software Engineer at O'Reilly Auto Parts develops a",
    description: [['The base salary', 'benefits'], ["What You'll Do", 'duties']],
    requirements: [
      ['Desired:', 'preferred'], ['Location:', 'work'], ['About Us', 'company'],
      ['We have several career paths', 'benefits'],
    ],
  },
  'ERP Product Configuration': {
    opening: "Pay Range: $81k - $102k, depending on experience.This role i",
    description: [['', 'benefits'], ['This role is responsible', 'description']],
    requirements: [
      ['', 'duties'], ['Minimum Qualifications', 'requirements'],
      ['Fenestration industry experience', 'preferred'], ['MITER Brands', 'policy'],
    ],
  },
  'Senior Salesforce Software Engineer': {
    opening: "Senior Salesforce Software Engineer, Salesforce declarative ",
    description: [
      ['(VISA INDEPENDENT ONLY)', 'requirements'], ['W2Remote', 'work'],
      ['Software Engineer with a Salesforce background', 'requirements'],
      ['Financial Services Industry experience is preferred', 'preferred'],
    ],
    requirements: [['', 'preferred'], ['Please share profiles', 'application']],
  },
  'Software Engineering Manager - Fiserv': {
    opening: "Calling all innovators  find your future at Fiserv.",
    description: [['', 'company'], ['What does a successful', 'description'], ['What you will do:', 'duties']],
    requirements: [
      ['What would be great to have:', 'preferred'], ['Perks at work:', 'benefits'],
      ['What you should know about us:', 'company'], ['Our commitment to Diversity', 'policy'],
      ['Warning about fake job posts:', 'application'],
    ],
  },
  'Senior Digital Electronic Engineer': {
    opening: "Our client is a growing Medical Device company located in Pa",
    description: [
      ['', 'company'], ['This role requires to be ONSITE', 'work'], ['We are searching', 'description'],
      ['Experience with tools like', 'requirements'],
    ],
    requirements: [
      ['', 'preferred'], ['Job Description:', 'duties'], ['Experience with Capture schematics', 'requirements'],
      ['Working closely with the manufacturing', 'duties'], ['Core Requirements:', 'requirements'],
      ['Will have some opportunity', 'duties'], ['Familiarity with Code Composer', 'requirements'],
    ],
  },
  'Senior Accountant': {
    opening: "Who We AreWere reinventing the egg protein business. At OvaI",
    description: [['', 'company'], ['This role is an incredible', 'description'], ['Key Responsibilities', 'duties']],
    requirements: [
      ['experience with Acumatica a plus', 'preferred'], ['Familiarity with or the ability', 'requirements'],
      ['Certified Public Accountant preferred', 'preferred'], ['Five to seven', 'requirements'],
      ['Experience in a multi-facility', 'preferred'], ['OvaInnovations is strongly committed', 'policy'],
    ],
  },
}));
