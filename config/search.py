search_terms = ["Python Developer", "AI Engineer", "ML Engineer", "Data Scientist", "Data Analyst", "Gen AI Engineer", "MLOps", "Software Engineer", "Software Developer", "Product Manager"]
search_location = "India"

# Platform selection mode:
# - "ask" shows a popup each run to choose platform(s)
# - "linkedin", "naukri", "internet", "linkedin+naukri", "linkedin+internet", "naukri+internet", "all"
# - "all"
platform_choice = "ask"

# Run parallel job discovery on Naukri along with LinkedIn.
enable_naukri_parallel = True

# Run internet-wide job discovery worker (searches web and attempts no-login apply flows).
enable_internet_parallel = True

# If internet flow hits login/signup gate, attempt auth with configured credentials.
internet_allow_auth = True

# Run Naukri worker in headless mode.
portal_run_in_background = False

# Attempt end-to-end auto apply for discovered jobs.
portal_full_auto_apply = True

# Pages to scan per search term on Naukri.
portal_max_pages = 2

# Max links to save per term per portal.
portal_max_jobs_per_term = 30

# Wait time between portal page loads (seconds).
portal_wait_seconds = 3

# Max submit clicks/check loops per job apply flow.
portal_submit_attempts = 3

# Pages of internet search results to scan per term.
internet_search_pages = 1

# Max internet links to process per term.
internet_max_jobs_per_term = 20

randomize_search_order = False 
sort_by = ""                     
date_posted = "Any time"       
salary = ""                       
experience_level = []     
switch_number = 30
easy_apply_only = True
industry = []
benefits = []
job_type = []                    
on_site = []                      
companies = []                    
location = []                      
job_function = []                  
job_titles = []                    
commitments = []                 
under_10_applicants = False       
in_your_network = False           
fair_chance_employer = False      
pause_after_filters = False 
about_company_bad_words = ["Crossover"]
about_company_good_words = []
bad_words = []
security_clearance = False  
did_masters = False     
current_experience = 0
