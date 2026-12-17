# DPD mapper evaluation, 2026-12-17 12:13

Rescored from the saved answers in `eval/results/20261217-120233`.

Model: `claude-sonnet-5-5`. Answer keys: `eval/answer_keys/`. Scores are means over the runs (± half the spread).

| Vendor | Mode | Runs | Precision | Recall | F1 | Struct-field recall | Struct-field precision |
|---|---|---|---|---|---|---|---|
| cms | rows: rules | 1 | 92% | 38% | 53% | 38% | 100% |
| cms | rows: ai (hide) | 3 | 80% ±8% | 73% ±6% | 76% ±5% | 54% ±6% | 81% ±2% |
| cms | rows: ai+rules (hide) | 3 | 81% ±5% | 64% ±2% | 71% ±2% | 38% | 100% |
| cms | rows: ai (keep) | 3 | 79% ±2% | 68% ±8% | 72% ±3% | 38% ±19% | 72% ±8% |
| cms | rows: ai+rules (keep) | 3 | 80% ±1% | 62% ±3% | 70% ±2% | 29% ±6% | 89% ±17% |
| coresignal | rows: rules | 1 | 100% | 7% | 14% | 0% | 0% |
| coresignal | rows: ai (hide) | 3 | 96% | 100% | 98% | 95% | 93% |
| coresignal | rows: ai+rules (hide) | 3 | 96% | 100% | 98% | 95% | 93% |
| coresignal | rows: ai (keep) | 3 | 96% | 96% ±6% | 96% ±3% | 95% | 93% |
| coresignal | rows: ai+rules (keep) | 3 | 96% | 96% ±6% | 96% ±3% | 95% | 93% |

## cms (rows)

Input: The CMS national file (Doctors and Clinicians), as DPD stores it: etl-datahouse/prod/profiles/cms/doctors_clinicians/delta. 2000 rows in the sample file, 20 sent to Claude, 33 columns. Answer key: 32 (DPD column, source column) pairs, 8 struct fields.

### rules
- **Missed (in the key, not proposed):** `clinician_type <- cred`, `clinician_type <- pri_spec`, `currentPositions <- citytown`, `currentPositions <- pri_spec`, `currentPositions <- state`, `education <- cred`, `fullName <- suff`, `headline <- pri_spec`, `mvp_company_name <- facility_name`, `profile_created_at <- source_released`, `profile_last_refreshed_date <- source_released`, `secondary_specialties <- sec_spec_1`, `secondary_specialties <- sec_spec_2`, `secondary_specialties <- sec_spec_3`, `secondary_specialties <- sec_spec_4`, `skills <- pri_spec`, `skills <- sec_spec_1`, `skills <- sec_spec_2`, `skills <- sec_spec_3`, `skills <- sec_spec_4`
- **Wrong or extra (proposed, not in the key):** `certification <- cred`
- **Missed struct fields:** `currentPositions.location <- citytown/state`, `currentPositions.raw_title <- pri_spec`, `currentPositions.title <- pri_spec`, `education.i18nEndDate <- grd_yr`, `education.raw_degree <- cred`

### ai (hide)
- **Missed (in the key, not proposed):** `clinician_type <- pri_spec` (3/3), `profile_last_refreshed_date <- source_released` (3/3), `skills <- pri_spec` (3/3), `skills <- sec_spec_1` (3/3), `skills <- sec_spec_2` (3/3), `skills <- sec_spec_3` (3/3), `skills <- sec_spec_4` (3/3), `profile_created_at <- source_released` (2/3), `currentPositions <- citytown` (1/3), `currentPositions <- pri_spec` (1/3), `currentPositions <- state` (1/3)
- **Wrong or extra (proposed, not in the key):** `location <- zip_code` (3/3), `phone_numbers <- telephone_number` (3/3), `profile_last_refreshed_date <- source_modified` (3/3), `country <- state` (2/3), `location <- adr_ln_1` (2/3), `location <- adr_ln_2` (2/3), `currentPositions <- adr_ln_1` (1/3), `currentPositions <- adr_ln_2` (1/3), `currentPositions <- zip_code` (1/3)
- **Missed struct fields:** `currentPositions.raw_title <- pri_spec` (3/3), `education.i18nEndDate <- grd_yr` (3/3), `education.raw_degree <- cred` (3/3), `currentPositions.location <- citytown/state` (2/3)
- **Wrong struct fields:** `education.degree_name <- cred` (3/3)

### ai+rules (hide)
- **Missed (in the key, not proposed):** `clinician_type <- pri_spec` (3/3), `currentPositions <- citytown` (3/3), `currentPositions <- pri_spec` (3/3), `currentPositions <- state` (3/3), `education <- cred` (3/3), `profile_last_refreshed_date <- source_released` (3/3), `skills <- pri_spec` (3/3), `skills <- sec_spec_1` (3/3), `skills <- sec_spec_2` (3/3), `skills <- sec_spec_3` (3/3), `skills <- sec_spec_4` (3/3), `profile_created_at <- source_released` (2/3)
- **Wrong or extra (proposed, not in the key):** `location <- zip_code` (3/3), `phone_numbers <- telephone_number` (3/3), `profile_last_refreshed_date <- source_modified` (3/3), `country <- state` (2/3), `location <- adr_ln_1` (2/3), `location <- adr_ln_2` (2/3)
- **Missed struct fields:** `currentPositions.location <- citytown/state` (3/3), `currentPositions.raw_title <- pri_spec` (3/3), `currentPositions.title <- pri_spec` (3/3), `education.i18nEndDate <- grd_yr` (3/3), `education.raw_degree <- cred` (3/3)

### ai (keep)
- **Missed (in the key, not proposed):** `clinician_type <- pri_spec` (3/3), `profile_last_refreshed_date <- source_released` (3/3), `skills <- pri_spec` (3/3), `skills <- sec_spec_1` (3/3), `skills <- sec_spec_2` (3/3), `skills <- sec_spec_3` (3/3), `skills <- sec_spec_4` (3/3), `currentPositions <- citytown` (2/3), `currentPositions <- facility_name` (2/3), `currentPositions <- pri_spec` (2/3), `currentPositions <- state` (2/3), `profile_created_at <- source_released` (2/3)
- **Wrong or extra (proposed, not in the key):** `location <- adr_ln_1` (3/3), `location <- adr_ln_2` (3/3), `location <- zip_code` (3/3), `phone_numbers <- telephone_number` (3/3), `profile_last_refreshed_date <- source_modified` (3/3), `currentPositions <- adr_ln_1` (1/3), `currentPositions <- adr_ln_2` (1/3), `currentPositions <- zip_code` (1/3)
- **Missed struct fields:** `currentPositions.raw_title <- pri_spec` (3/3), `education.i18nEndDate <- grd_yr` (3/3), `education.raw_degree <- cred` (3/3), `currentPositions.companyName <- facility_name` (2/3), `currentPositions.location <- citytown/state` (2/3), `currentPositions.title <- pri_spec` (2/3)
- **Wrong struct fields:** `education.degree_name <- cred` (3/3)

### ai+rules (keep)
- **Missed (in the key, not proposed):** `clinician_type <- pri_spec` (3/3), `currentPositions <- citytown` (3/3), `currentPositions <- pri_spec` (3/3), `currentPositions <- state` (3/3), `profile_last_refreshed_date <- source_released` (3/3), `skills <- pri_spec` (3/3), `skills <- sec_spec_1` (3/3), `skills <- sec_spec_2` (3/3), `skills <- sec_spec_3` (3/3), `skills <- sec_spec_4` (3/3), `education <- cred` (2/3), `currentPositions <- facility_name` (2/3), `profile_created_at <- source_released` (2/3)
- **Wrong or extra (proposed, not in the key):** `location <- adr_ln_1` (3/3), `location <- adr_ln_2` (3/3), `location <- zip_code` (3/3), `phone_numbers <- telephone_number` (3/3), `profile_last_refreshed_date <- source_modified` (3/3)
- **Missed struct fields:** `currentPositions.location <- citytown/state` (3/3), `currentPositions.raw_title <- pri_spec` (3/3), `currentPositions.title <- pri_spec` (3/3), `education.i18nEndDate <- grd_yr` (3/3), `education.raw_degree <- cred` (3/3), `currentPositions.companyName <- facility_name` (2/3)
- **Wrong struct fields:** `education.degree_name <- cred` (1/3)

## coresignal (rows)

Input: Raw CoreSignal member records: coresignal-draup-deliveries/linkedin/member/<month>/*.json.gz. 576 rows in the sample file, 20 sent to Claude, 53 columns. Answer key: 27 (DPD column, source column) pairs, 56 struct fields.

Key entries not scored (the source column is not in this input):
- causes <- ['volunteering_cares']: not in this input

### rules
- **Missed (in the key, not proposed):** `certification <- certifications`, `country <- country`, `courses <- courses`, `currentPositions <- experience`, `education <- education`, `headline_location <- location`, `honors <- awards`, `languages <- languages`, `linkedin_connections <- connections_count`, `organizations <- organizations`, `pastPositions <- experience`, `patents <- patents`, `profile_created_at <- created_at`, `profile_last_refreshed_date <- updated_at`, `projects <- projects`, `publicLink <- profile_url`, `public_profile_id <- public_profile_id`, `publications <- publications`, `raw_headline <- headline`, `raw_summary <- summary`, `recommendations <- recommendations`, `skills <- inferred_skills`, `test_scores <- test_scores`, `volunteering <- volunteering_positions`, `websites <- websites`
- **Missed struct fields:** `certification.authority <- issuer`, `certification.i18nEndDate <- date_to`, `certification.i18nStartDate <- date_from`, `certification.name <- title`, `certification.url <- issuer_url`, `courses.name <- title`, `currentPositions.companyName <- company_name`, `currentPositions.endDateMonth <- date_to/date_to_month`, `currentPositions.endDateYear <- date_to/date_to_year`, `currentPositions.i18nEndDate <- date_to`, `currentPositions.i18nStartDate <- date_from`, `currentPositions.location <- location`, `currentPositions.raw_summary <- description`, `currentPositions.raw_title <- title`, `currentPositions.startDateMonth <- date_from/date_from_month`, `currentPositions.startDateYear <- date_from/date_from_year`, `currentPositions.title <- title`, `education.activities_and_societies <- activities_and_societies`, `education.degree_name <- program`, `education.endDateYear <- date_to/date_to_year`, `education.field_of_study <- program`, `education.i18nEndDate <- date_to`, `education.i18nStartDate <- date_from`, `education.raw_degree <- program`, `education.schoolName <- institution`, `education.startDateYear <- date_from/date_from_year`, `education.summary <- description`, `education.website <- institution_url`, `honors.description <- description`, `honors.issuer <- issuer`, `honors.title <- title`, `languages.languageName <- language`, `languages.proficiency <- proficiency`, `organizations.name <- organization`, `organizations.position <- position`, `pastPositions.companyName <- company_name`, `pastPositions.endDateMonth <- date_to/date_to_month`, `pastPositions.endDateYear <- date_to/date_to_year`, `pastPositions.i18nEndDate <- date_to`, `pastPositions.i18nStartDate <- date_from`, `pastPositions.location <- location`, `pastPositions.raw_summary <- description`, `pastPositions.raw_title <- title`, `pastPositions.startDateMonth <- date_from/date_from_month`, `pastPositions.startDateYear <- date_from/date_from_year`, `pastPositions.title <- title`, `publications.i18nPublicationDate <- date`, `publications.publisher <- publisher`, `publications.summary <- description`, `publications.title <- title`, `publications.url <- publication_url`, `volunteering.cause <- cause`, `volunteering.companyName <- organization`, `volunteering.description <- description`, `volunteering.role <- role`, `websites.url <- personal_website`

### ai (hide)
- **Wrong or extra (proposed, not in the key):** `logo_url <- profile_photo_url` (3/3)
- **Missed struct fields:** `certification.url <- issuer_url` (3/3), `education.degree_name <- program` (3/3), `education.field_of_study <- program` (3/3)
- **Wrong struct fields:** `certification.licenseNumber <- credential_id` (3/3), `certification.url <- certificate_url` (3/3), `currentPositions.company_linkedin_url <- company_url` (3/3), `pastPositions.company_linkedin_url <- company_url` (3/3)

### ai+rules (hide)
- **Wrong or extra (proposed, not in the key):** `logo_url <- profile_photo_url` (3/3)
- **Missed struct fields:** `certification.url <- issuer_url` (3/3), `education.degree_name <- program` (3/3), `education.field_of_study <- program` (3/3)
- **Wrong struct fields:** `certification.licenseNumber <- credential_id` (3/3), `certification.url <- certificate_url` (3/3), `currentPositions.company_linkedin_url <- company_url` (3/3), `pastPositions.company_linkedin_url <- company_url` (3/3)

### ai (keep)
- **Missed (in the key, not proposed):** `patents <- patents` (1/3), `projects <- projects` (1/3), `test_scores <- test_scores` (1/3)
- **Wrong or extra (proposed, not in the key):** `logo_url <- profile_photo_url` (3/3)
- **Missed struct fields:** `certification.url <- issuer_url` (3/3), `education.degree_name <- program` (3/3), `education.field_of_study <- program` (3/3)
- **Wrong struct fields:** `certification.licenseNumber <- credential_id` (3/3), `certification.url <- certificate_url` (3/3), `currentPositions.company_linkedin_url <- company_url` (3/3), `pastPositions.company_linkedin_url <- company_url` (3/3)

### ai+rules (keep)
- **Missed (in the key, not proposed):** `patents <- patents` (1/3), `projects <- projects` (1/3), `test_scores <- test_scores` (1/3)
- **Wrong or extra (proposed, not in the key):** `logo_url <- profile_photo_url` (3/3)
- **Missed struct fields:** `certification.url <- issuer_url` (3/3), `education.degree_name <- program` (3/3), `education.field_of_study <- program` (3/3)
- **Wrong struct fields:** `certification.licenseNumber <- credential_id` (3/3), `certification.url <- certificate_url` (3/3), `currentPositions.company_linkedin_url <- company_url` (3/3), `pastPositions.company_linkedin_url <- company_url` (3/3)
