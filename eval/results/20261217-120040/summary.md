# DPD mapper evaluation, 2026-12-17 12:00

Model: `claude-sonnet-5-5`. Answer keys: `eval/answer_keys/`. Scores are means over the runs (± half the spread).

| Vendor | Mode | Runs | Precision | Recall | F1 | Struct-field recall | Struct-field precision |
|---|---|---|---|---|---|---|---|
| cms | rules | 1 | 92% | 38% | 53% | 33% | 100% |
| cms | ai (hide) | 3 | 77% ±4% | 60% ±14% | 67% ±9% | 37% ±17% | 86% ±12% |
| cms | ai+rules (hide) | 3 | 79% ±6% | 56% ±9% | 66% ±8% | 26% ±6% | 92% ±12% |
| cms | ai (keep) | 3 | 79% ±3% | 57% ±5% | 66% ±3% | 33% ±17% | 72% ±8% |
| cms | ai+rules (keep) | 3 | 78% ±3% | 55% ±5% | 65% ±3% | 26% ±6% | 92% ±12% |
| coresignal | rules | 1 | 100% | 8% | 14% | 0% | 0% |
| coresignal | ai (hide) | 3 | 93% | 100% | 96% | 92% | 63% |
| coresignal | ai+rules (hide) | 3 | 93% | 100% | 96% | 92% | 63% |
| coresignal | ai (keep) | 3 | 93% | 96% ±6% | 94% ±3% | 92% | 63% |
| coresignal | ai+rules (keep) | 3 | 93% | 96% ±6% | 94% ±3% | 92% | 63% |

## cms

Input: The CMS national file (Doctors and Clinicians), as DPD stores it: etl-datahouse/prod/profiles/cms/doctors_clinicians/delta. 2000 rows in the sample file, 20 sent to Claude, 33 columns. Answer key: 32 (DPD column, source column) pairs, 9 struct fields.

### rules
- **Missed (in the key, not proposed):** `clinician_type <- cred`, `clinician_type <- pri_spec`, `currentPositions <- citytown`, `currentPositions <- pri_spec`, `currentPositions <- state`, `education <- cred`, `fullName <- suff`, `headline <- pri_spec`, `mvp_company_name <- facility_name`, `profile_created_at <- source_released`, `profile_last_refreshed_date <- source_released`, `secondary_specialties <- sec_spec_1`, `secondary_specialties <- sec_spec_2`, `secondary_specialties <- sec_spec_3`, `secondary_specialties <- sec_spec_4`, `skills <- pri_spec`, `skills <- sec_spec_1`, `skills <- sec_spec_2`, `skills <- sec_spec_3`, `skills <- sec_spec_4`
- **Wrong or extra (proposed, not in the key):** `certification <- cred`
- **Missed struct fields:** `currentPositions.location <- citytown`, `currentPositions.location <- state`, `currentPositions.raw_title <- pri_spec`, `currentPositions.title <- pri_spec`, `education.i18nEndDate <- grd_yr`, `education.raw_degree <- cred`

### ai (hide)
- **Missed (in the key, not proposed):** `clinician_type <- pri_spec` (3/3), `profile_last_refreshed_date <- source_released` (3/3), `skills <- pri_spec` (3/3), `skills <- sec_spec_1` (3/3), `skills <- sec_spec_2` (3/3), `skills <- sec_spec_3` (3/3), `skills <- sec_spec_4` (3/3), `currentPositions <- citytown` (2/3), `currentPositions <- facility_name` (2/3), `currentPositions <- pri_spec` (2/3), `currentPositions <- state` (2/3), `secondary_specialties <- sec_spec_1` (2/3), `secondary_specialties <- sec_spec_2` (2/3), `secondary_specialties <- sec_spec_3` (2/3), `secondary_specialties <- sec_spec_4` (2/3), `education <- cred` (1/3)
- **Wrong or extra (proposed, not in the key):** `location <- zip_code` (3/3), `phone_numbers <- telephone_number` (3/3), `profile_last_refreshed_date <- source_modified` (3/3), `secondary_specialties <- sec_spec_all` (2/3), `location <- adr_ln_1` (1/3), `location <- adr_ln_2` (1/3), `country <- state` (1/3), `currentPositions <- adr_ln_1` (1/3), `currentPositions <- adr_ln_2` (1/3), `currentPositions <- zip_code` (1/3)
- **Missed struct fields:** `currentPositions.location <- state` (3/3), `currentPositions.raw_title <- pri_spec` (3/3), `education.raw_degree <- cred` (3/3), `currentPositions.companyName <- facility_name` (2/3), `currentPositions.location <- citytown` (2/3), `currentPositions.title <- pri_spec` (2/3), `education.i18nEndDate <- grd_yr` (2/3)
- **Wrong struct fields:** `education.degree_name <- cred` (2/3)

### ai+rules (hide)
- **Missed (in the key, not proposed):** `clinician_type <- pri_spec` (3/3), `currentPositions <- citytown` (3/3), `currentPositions <- pri_spec` (3/3), `currentPositions <- state` (3/3), `profile_last_refreshed_date <- source_released` (3/3), `skills <- pri_spec` (3/3), `skills <- sec_spec_1` (3/3), `skills <- sec_spec_2` (3/3), `skills <- sec_spec_3` (3/3), `skills <- sec_spec_4` (3/3), `currentPositions <- facility_name` (2/3), `education <- cred` (2/3), `secondary_specialties <- sec_spec_1` (2/3), `secondary_specialties <- sec_spec_2` (2/3), `secondary_specialties <- sec_spec_3` (2/3), `secondary_specialties <- sec_spec_4` (2/3)
- **Wrong or extra (proposed, not in the key):** `location <- zip_code` (3/3), `phone_numbers <- telephone_number` (3/3), `profile_last_refreshed_date <- source_modified` (3/3), `secondary_specialties <- sec_spec_all` (2/3), `location <- adr_ln_1` (1/3), `location <- adr_ln_2` (1/3), `country <- state` (1/3)
- **Missed struct fields:** `currentPositions.location <- citytown` (3/3), `currentPositions.location <- state` (3/3), `currentPositions.raw_title <- pri_spec` (3/3), `currentPositions.title <- pri_spec` (3/3), `education.i18nEndDate <- grd_yr` (3/3), `education.raw_degree <- cred` (3/3), `currentPositions.companyName <- facility_name` (2/3)
- **Wrong struct fields:** `education.degree_name <- cred` (1/3)

### ai (keep)
- **Missed (in the key, not proposed):** `clinician_type <- pri_spec` (3/3), `currentPositions <- citytown` (3/3), `currentPositions <- pri_spec` (3/3), `currentPositions <- state` (3/3), `profile_last_refreshed_date <- source_released` (3/3), `skills <- pri_spec` (3/3), `skills <- sec_spec_1` (3/3), `skills <- sec_spec_2` (3/3), `skills <- sec_spec_3` (3/3), `skills <- sec_spec_4` (3/3), `secondary_specialties <- sec_spec_1` (2/3), `secondary_specialties <- sec_spec_2` (2/3), `secondary_specialties <- sec_spec_3` (2/3), `secondary_specialties <- sec_spec_4` (2/3), `currentPositions <- facility_name` (2/3), `profile_created_at <- source_released` (1/3)
- **Wrong or extra (proposed, not in the key):** `location <- zip_code` (3/3), `phone_numbers <- telephone_number` (3/3), `profile_last_refreshed_date <- source_modified` (3/3), `location <- adr_ln_1` (2/3), `location <- adr_ln_2` (2/3), `secondary_specialties <- sec_spec_all` (2/3)
- **Missed struct fields:** `currentPositions.location <- state` (3/3), `currentPositions.raw_title <- pri_spec` (3/3), `education.i18nEndDate <- grd_yr` (3/3), `education.raw_degree <- cred` (3/3), `currentPositions.companyName <- facility_name` (2/3), `currentPositions.location <- citytown` (2/3), `currentPositions.title <- pri_spec` (2/3)
- **Wrong struct fields:** `education.degree_name <- cred` (3/3)

### ai+rules (keep)
- **Missed (in the key, not proposed):** `clinician_type <- pri_spec` (3/3), `currentPositions <- citytown` (3/3), `currentPositions <- pri_spec` (3/3), `currentPositions <- state` (3/3), `profile_last_refreshed_date <- source_released` (3/3), `skills <- pri_spec` (3/3), `skills <- sec_spec_1` (3/3), `skills <- sec_spec_2` (3/3), `skills <- sec_spec_3` (3/3), `skills <- sec_spec_4` (3/3), `secondary_specialties <- sec_spec_1` (2/3), `secondary_specialties <- sec_spec_2` (2/3), `secondary_specialties <- sec_spec_3` (2/3), `secondary_specialties <- sec_spec_4` (2/3), `currentPositions <- facility_name` (2/3), `education <- cred` (2/3), `profile_created_at <- source_released` (1/3)
- **Wrong or extra (proposed, not in the key):** `location <- zip_code` (3/3), `phone_numbers <- telephone_number` (3/3), `profile_last_refreshed_date <- source_modified` (3/3), `location <- adr_ln_1` (2/3), `location <- adr_ln_2` (2/3), `secondary_specialties <- sec_spec_all` (2/3)
- **Missed struct fields:** `currentPositions.location <- citytown` (3/3), `currentPositions.location <- state` (3/3), `currentPositions.raw_title <- pri_spec` (3/3), `currentPositions.title <- pri_spec` (3/3), `education.i18nEndDate <- grd_yr` (3/3), `education.raw_degree <- cred` (3/3), `currentPositions.companyName <- facility_name` (2/3)
- **Wrong struct fields:** `education.degree_name <- cred` (1/3)

## coresignal

Input: Raw CoreSignal member records: coresignal-draup-deliveries/linkedin/member/<month>/*.json.gz. 576 rows in the sample file, 20 sent to Claude, 53 columns. Answer key: 26 (DPD column, source column) pairs, 39 struct fields.

Key entries not scored (the source column is not in this input):
- skills <- ['skills']: not in this input
- causes <- ['volunteering_cares']: not in this input

### rules
- **Missed (in the key, not proposed):** `certification <- certifications`, `country <- country`, `courses <- courses`, `currentPositions <- experience`, `education <- education`, `headline_location <- location`, `honors <- awards`, `languages <- languages`, `linkedin_connections <- connections_count`, `organizations <- organizations`, `pastPositions <- experience`, `patents <- patents`, `profile_created_at <- created_at`, `profile_last_refreshed_date <- updated_at`, `projects <- projects`, `publicLink <- profile_url`, `public_profile_id <- public_profile_id`, `publications <- publications`, `raw_headline <- headline`, `raw_summary <- summary`, `recommendations <- recommendations`, `test_scores <- test_scores`, `volunteering <- volunteering_positions`, `websites <- websites`
- **Missed struct fields:** `certification.authority <- issuer`, `certification.i18nEndDate <- date_to`, `certification.i18nStartDate <- date_from`, `certification.name <- title`, `certification.url <- issuer_url`, `currentPositions.companyName <- company_name`, `currentPositions.i18nEndDate <- date_to`, `currentPositions.i18nStartDate <- date_from`, `currentPositions.location <- location`, `currentPositions.raw_summary <- description`, `currentPositions.raw_title <- title`, `currentPositions.title <- title`, `education.activities_and_societies <- activities_and_societies`, `education.degree_name <- program`, `education.field_of_study <- program`, `education.i18nEndDate <- date_to`, `education.i18nStartDate <- date_from`, `education.raw_degree <- program`, `education.schoolName <- institution`, `education.summary <- description`, `education.website <- institution_url`, `honors.description <- description`, `honors.issuer <- issuer`, `honors.title <- title`, `languages.languageName <- language`, `languages.proficiency <- proficiency`, `organizations.name <- organization`, `organizations.position <- position`, `pastPositions.companyName <- company_name`, `pastPositions.i18nEndDate <- date_to`, `pastPositions.i18nStartDate <- date_from`, `pastPositions.location <- location`, `pastPositions.raw_summary <- description`, `pastPositions.raw_title <- title`, `pastPositions.title <- title`, `volunteering.cause <- cause`, `volunteering.companyName <- organization`, `volunteering.description <- description`, `volunteering.role <- role`

### ai (hide)
- **Wrong or extra (proposed, not in the key):** `logo_url <- profile_photo_url` (3/3), `skills <- inferred_skills` (3/3)
- **Missed struct fields:** `certification.url <- issuer_url` (3/3), `education.degree_name <- program` (3/3), `education.field_of_study <- program` (3/3)
- **Wrong struct fields:** `certification.licenseNumber <- credential_id` (3/3), `certification.url <- certificate_url` (3/3), `courses.name <- title` (3/3), `currentPositions.company_linkedin_url <- company_url` (3/3), `currentPositions.endDateMonth <- date_to_month` (3/3), `currentPositions.endDateYear <- date_to_year` (3/3), `currentPositions.startDateMonth <- date_from_month` (3/3), `currentPositions.startDateYear <- date_from_year` (3/3), `education.endDateYear <- date_to_year` (3/3), `education.startDateYear <- date_from_year` (3/3), `pastPositions.company_linkedin_url <- company_url` (3/3), `pastPositions.endDateMonth <- date_to_month` (3/3), `pastPositions.endDateYear <- date_to_year` (3/3), `pastPositions.startDateMonth <- date_from_month` (3/3), `pastPositions.startDateYear <- date_from_year` (3/3), `publications.i18nPublicationDate <- date` (3/3), `publications.publisher <- publisher` (3/3), `publications.summary <- description` (3/3), `publications.title <- title` (3/3), `publications.url <- publication_url` (3/3), `websites.url <- personal_website` (3/3)

### ai+rules (hide)
- **Wrong or extra (proposed, not in the key):** `logo_url <- profile_photo_url` (3/3), `skills <- inferred_skills` (3/3)
- **Missed struct fields:** `certification.url <- issuer_url` (3/3), `education.degree_name <- program` (3/3), `education.field_of_study <- program` (3/3)
- **Wrong struct fields:** `certification.licenseNumber <- credential_id` (3/3), `certification.url <- certificate_url` (3/3), `courses.name <- title` (3/3), `currentPositions.company_linkedin_url <- company_url` (3/3), `currentPositions.endDateMonth <- date_to_month` (3/3), `currentPositions.endDateYear <- date_to_year` (3/3), `currentPositions.startDateMonth <- date_from_month` (3/3), `currentPositions.startDateYear <- date_from_year` (3/3), `education.endDateYear <- date_to_year` (3/3), `education.startDateYear <- date_from_year` (3/3), `pastPositions.company_linkedin_url <- company_url` (3/3), `pastPositions.endDateMonth <- date_to_month` (3/3), `pastPositions.endDateYear <- date_to_year` (3/3), `pastPositions.startDateMonth <- date_from_month` (3/3), `pastPositions.startDateYear <- date_from_year` (3/3), `publications.i18nPublicationDate <- date` (3/3), `publications.publisher <- publisher` (3/3), `publications.summary <- description` (3/3), `publications.title <- title` (3/3), `publications.url <- publication_url` (3/3), `websites.url <- personal_website` (3/3)

### ai (keep)
- **Missed (in the key, not proposed):** `patents <- patents` (1/3), `projects <- projects` (1/3), `test_scores <- test_scores` (1/3)
- **Wrong or extra (proposed, not in the key):** `logo_url <- profile_photo_url` (3/3), `skills <- inferred_skills` (3/3)
- **Missed struct fields:** `certification.url <- issuer_url` (3/3), `education.degree_name <- program` (3/3), `education.field_of_study <- program` (3/3)
- **Wrong struct fields:** `certification.licenseNumber <- credential_id` (3/3), `certification.url <- certificate_url` (3/3), `courses.name <- title` (3/3), `currentPositions.company_linkedin_url <- company_url` (3/3), `currentPositions.endDateMonth <- date_to_month` (3/3), `currentPositions.endDateYear <- date_to_year` (3/3), `currentPositions.startDateMonth <- date_from_month` (3/3), `currentPositions.startDateYear <- date_from_year` (3/3), `education.endDateYear <- date_to_year` (3/3), `education.startDateYear <- date_from_year` (3/3), `pastPositions.company_linkedin_url <- company_url` (3/3), `pastPositions.endDateMonth <- date_to_month` (3/3), `pastPositions.endDateYear <- date_to_year` (3/3), `pastPositions.startDateMonth <- date_from_month` (3/3), `pastPositions.startDateYear <- date_from_year` (3/3), `publications.i18nPublicationDate <- date` (3/3), `publications.publisher <- publisher` (3/3), `publications.summary <- description` (3/3), `publications.title <- title` (3/3), `publications.url <- publication_url` (3/3), `websites.url <- personal_website` (3/3)

### ai+rules (keep)
- **Missed (in the key, not proposed):** `patents <- patents` (1/3), `projects <- projects` (1/3), `test_scores <- test_scores` (1/3)
- **Wrong or extra (proposed, not in the key):** `logo_url <- profile_photo_url` (3/3), `skills <- inferred_skills` (3/3)
- **Missed struct fields:** `certification.url <- issuer_url` (3/3), `education.degree_name <- program` (3/3), `education.field_of_study <- program` (3/3)
- **Wrong struct fields:** `certification.licenseNumber <- credential_id` (3/3), `certification.url <- certificate_url` (3/3), `courses.name <- title` (3/3), `currentPositions.company_linkedin_url <- company_url` (3/3), `currentPositions.endDateMonth <- date_to_month` (3/3), `currentPositions.endDateYear <- date_to_year` (3/3), `currentPositions.startDateMonth <- date_from_month` (3/3), `currentPositions.startDateYear <- date_from_year` (3/3), `education.endDateYear <- date_to_year` (3/3), `education.startDateYear <- date_from_year` (3/3), `pastPositions.company_linkedin_url <- company_url` (3/3), `pastPositions.endDateMonth <- date_to_month` (3/3), `pastPositions.endDateYear <- date_to_year` (3/3), `pastPositions.startDateMonth <- date_from_month` (3/3), `pastPositions.startDateYear <- date_from_year` (3/3), `publications.i18nPublicationDate <- date` (3/3), `publications.publisher <- publisher` (3/3), `publications.summary <- description` (3/3), `publications.title <- title` (3/3), `publications.url <- publication_url` (3/3), `websites.url <- personal_website` (3/3)
