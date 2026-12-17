# DPD mapper evaluation, 2026-12-17 12:17

Model: `claude-sonnet-5-5`. Answer keys: `eval/answer_keys/`. Scores are means over the runs (± half the spread).

| Vendor | Mode | Runs | Precision | Recall | F1 | Struct-field recall | Struct-field precision |
|---|---|---|---|---|---|---|---|
| b2b | schema: ai (hide) | 3 | 92% | 97% ±2% | 95% ±1% | 82% | 99% ±2% |
| cms | schema: ai (hide) | 3 | 80% | 62% | 70% | 25% | 100% |
| coresignal | schema: ai (hide) | 3 | 96% | 100% | 98% | 95% | 93% |
| crunchbase | schema: ai (hide) | 3 | 66% ±1% | 89% | 76% ±1% | 57% | 81% |
| doximity | schema: ai (hide) | 3 | 76% ±3% | 67% | 71% ±1% | 61% ±2% | 93% |
| google_scholar | schema: ai (hide) | 3 | 100% | 83% ±4% | 91% ±2% | 50% | 100% |
| healthgrades | schema: ai (hide) | 3 | 92% | 57% | 71% | 0% | 0% |

## b2b (schema)

Input: The raw B2B parquet record (LinkedIn vendor), names and types only. column names, types and nested fields only, no rows, 25 columns. Answer key: 25 (DPD column, source column) pairs, 67 struct fields.

### ai (hide)
- **Missed (in the key, not proposed):** `profiles <- link.linkedin` (2/3)
- **Wrong or extra (proposed, not in the key):** `mvp_company_name <- company` (3/3), `twitter_handle <- link.twitter` (3/3)
- **Missed struct fields:** `currentPositions.endDateMonth <- profile_positions.date.end` (3/3), `currentPositions.endDateYear <- profile_positions.date.end` (3/3), `currentPositions.startDateMonth <- profile_positions.date.start` (3/3), `currentPositions.startDateYear <- profile_positions.date.start` (3/3), `education.endDateYear <- date.end` (3/3), `education.raw_degree <- degree_name/field_of_study` (3/3), `education.startDateYear <- date.start` (3/3), `pastPositions.endDateMonth <- profile_positions.date.end` (3/3), `pastPositions.endDateYear <- profile_positions.date.end` (3/3), `pastPositions.startDateMonth <- profile_positions.date.start` (3/3), `pastPositions.startDateYear <- profile_positions.date.start` (3/3), `profiles.url <- link.facebook/link.linkedin/link.twitter` (3/3)
- **Wrong struct fields:** `profiles.network <- literal 'facebook' / 'twitter'` (1/3), `profiles.url <- link.facebook / link.twitter` (1/3)

## cms (schema)

Input: The CMS national file (Doctors and Clinicians), as DPD stores it: etl-datahouse/prod/profiles/cms/doctors_clinicians/delta. column names, types and nested fields only, no rows, 33 columns. Answer key: 32 (DPD column, source column) pairs, 8 struct fields.

### ai (hide)
- **Missed (in the key, not proposed):** `clinician_type <- pri_spec` (3/3), `currentPositions <- citytown` (3/3), `currentPositions <- facility_name` (3/3), `currentPositions <- pri_spec` (3/3), `currentPositions <- state` (3/3), `education <- cred` (3/3), `profile_last_refreshed_date <- source_released` (3/3), `skills <- pri_spec` (3/3), `skills <- sec_spec_1` (3/3), `skills <- sec_spec_2` (3/3), `skills <- sec_spec_3` (3/3), `skills <- sec_spec_4` (3/3)
- **Wrong or extra (proposed, not in the key):** `location <- adr_ln_1` (3/3), `location <- adr_ln_2` (3/3), `location <- zip_code` (3/3), `phone_numbers <- telephone_number` (3/3), `profile_last_refreshed_date <- source_modified` (3/3)
- **Missed struct fields:** `currentPositions.companyName <- facility_name` (3/3), `currentPositions.location <- citytown/state` (3/3), `currentPositions.raw_title <- pri_spec` (3/3), `currentPositions.title <- pri_spec` (3/3), `education.i18nEndDate <- grd_yr` (3/3), `education.raw_degree <- cred` (3/3)

## coresignal (schema)

Input: Raw CoreSignal member records: coresignal-draup-deliveries/linkedin/member/<month>/*.json.gz. column names, types and nested fields only, no rows, 53 columns. Answer key: 27 (DPD column, source column) pairs, 56 struct fields.

Key entries not scored (the source column is not in this input):
- causes <- ['volunteering_cares']: not in this input

### ai (hide)
- **Wrong or extra (proposed, not in the key):** `logo_url <- profile_photo_url` (3/3)
- **Missed struct fields:** `certification.url <- issuer_url` (3/3), `education.degree_name <- program` (3/3), `education.field_of_study <- program` (3/3)
- **Wrong struct fields:** `certification.licenseNumber <- credential_id` (3/3), `certification.url <- certificate_url` (3/3), `currentPositions.company_linkedin_url <- company_url` (3/3), `pastPositions.company_linkedin_url <- company_url` (3/3)

## crunchbase (schema)

Input: The merged Crunchbase people record (Mongo crunchbase_daily_sample.executive_merged_collection), names and types only. column names, types and nested fields only, no rows, 13 columns. Answer key: 19 (DPD column, source column) pairs, 23 struct fields.

### ai (hide)
- **Missed (in the key, not proposed):** `fullName <- person_overview.name` (3/3), `profile_last_refreshed_date <- person_overview.updated_at` (3/3)
- **Wrong or extra (proposed, not in the key):** `country <- person_overview.country_code` (3/3), `fullName <- name` (3/3), `mvp_company_name <- person_overview.featured_job_organization_name` (3/3), `profile_created_at <- loaded_at` (3/3), `profile_last_refreshed_date <- updated_at` (3/3), `profiles <- person_overview.facebook_url` (3/3), `profiles <- person_overview.linkedin_url` (3/3), `profiles <- person_overview.twitter_url` (3/3), `summary <- person_overview.description` (2/3)
- **Missed struct fields:** `currentPositions.endDateMonth <- ended_on` (3/3), `currentPositions.endDateYear <- ended_on` (3/3), `currentPositions.startDateMonth <- started_on` (3/3), `currentPositions.startDateYear <- started_on` (3/3), `education.endDateYear <- completed_on` (3/3), `education.raw_degree <- subject` (3/3), `pastPositions.endDateMonth <- ended_on` (3/3), `pastPositions.endDateYear <- ended_on` (3/3), `pastPositions.startDateMonth <- started_on` (3/3), `pastPositions.startDateYear <- started_on` (3/3)
- **Wrong struct fields:** `currentPositions.employment_type <- job_type` (3/3), `education.degree_name <- degree_type` (3/3), `pastPositions.employment_type <- job_type` (3/3)

## doximity (schema)

Input: The raw Doximity harvest record (Mongo executives.doximity_v1), names and types only. column names, types and nested fields only, no rows, 3 columns. Answer key: 30 (DPD column, source column) pairs, 22 struct fields.

### ai (hide)
- **Missed (in the key, not proposed):** `clinician_type <- professional_details.specialty` (3/3), `currentPositions <- professional_details.city` (3/3), `currentPositions <- professional_details.country` (3/3), `currentPositions <- professional_details.specialty` (3/3), `currentPositions <- professional_details.state` (3/3), `headline <- professional_details.user_job_title` (3/3), `news <- professional_details.press_mentions` (3/3), `publications <- professional_details.abstract_posters` (3/3), `publications <- professional_details.lectures` (3/3), `title <- professional_details.specialty` (3/3)
- **Wrong or extra (proposed, not in the key):** `country <- professional_details.country` (3/3), `headline <- professional_details.specialty` (3/3), `primary_specialties <- professional_details.specialty` (3/3), `profile_last_refreshed_date <- updated_at` (3/3), `title <- professional_details.user_job_title` (3/3), `languages <- professional_details.main_language` (2/3), `organizations <- professional_details.professional_memberships` (2/3)
- **Missed struct fields:** `currentPositions.location <- professional_details.city/professional_details.country/professional_details.state` (3/3), `currentPositions.raw_title <- professional_details.specialty` (3/3), `currentPositions.title <- professional_details.specialty` (3/3), `education.i18nEndDate <- end_year` (3/3), `education.i18nStartDate <- start_year` (3/3), `education.raw_degree <- other_details` (3/3), `news.posted_on <- value` (3/3), `news.title <- title` (3/3), `languages.languageName <- language` (2/3)
- **Wrong struct fields:** `education.summary <- other_details` (3/3)

## google_scholar (schema)

Input: The raw Google Scholar author record (Mongo executives.google_scholar) with its papers, names and types only. column names, types and nested fields only, no rows, 13 columns. Answer key: 14 (DPD column, source column) pairs, 6 struct fields.

### ai (hide)
- **Missed (in the key, not proposed):** `currentPositions <- designation` (3/3), `currentPositions <- organization` (3/3), `skills <- author_areas` (1/3)
- **Missed struct fields:** `currentPositions.companyName <- organization` (3/3), `currentPositions.raw_title <- designation` (3/3), `currentPositions.title <- designation` (3/3)

## healthgrades (schema)

Input: The raw Healthgrades harvest record (Mongo executives.healthgrades_v1), names and types only. column names, types and nested fields only, no rows, 8 columns. Answer key: 21 (DPD column, source column) pairs, 5 struct fields.

### ai (hide)
- **Missed (in the key, not proposed):** `clinician_type <- primary_specialty` (3/3), `currentPositions <- details.affiliated_hospitals` (3/3), `currentPositions <- details.bio` (3/3), `currentPositions <- details.office_locations` (3/3), `currentPositions <- primary_specialty` (3/3), `location <- details.office_locations` (3/3), `mvp_company_name <- details.affiliated_hospitals` (3/3), `skills <- details.procedures_list` (3/3), `title <- details.bio` (3/3)
- **Wrong or extra (proposed, not in the key):** `primary_specialties <- primary_specialty` (3/3)
- **Missed struct fields:** `currentPositions.companyName <- hospital_name` (3/3), `currentPositions.location <- practice_address_city/practice_address_state` (3/3), `currentPositions.raw_title <- details.bio/primary_specialty` (3/3), `currentPositions.title <- details.bio/primary_specialty` (3/3), `languages.languageName <- details.language_spoken` (3/3)
- **Wrong struct fields:** `languages.languageName <- language_spoken` (3/3)
