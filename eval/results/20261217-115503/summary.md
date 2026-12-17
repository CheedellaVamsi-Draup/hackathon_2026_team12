# DPD mapper evaluation, 2026-12-17 11:55

Model: `claude-sonnet-5-5`. Answer keys: `eval/answer_keys/`. Scores are means over the runs (± half the spread).

| Vendor | Mode | Runs | Precision | Recall | F1 | Struct-field recall | Struct-field precision |
|---|---|---|---|---|---|---|---|
| cms | rules | 1 | 92% | 38% | 53% | 33% | 100% |
| coresignal | rules | 1 | 100% | 8% | 14% | 0% | 0% |

## cms

Input: The CMS national file (Doctors and Clinicians), as DPD stores it: etl-datahouse/prod/profiles/cms/doctors_clinicians/delta. 2000 rows in the sample file, 20 sent to Claude, 33 columns. Answer key: 32 (DPD column, source column) pairs, 9 struct fields.

### rules
- **Missed (in the key, not proposed):** `clinician_type <- cred`, `clinician_type <- pri_spec`, `currentPositions <- citytown`, `currentPositions <- pri_spec`, `currentPositions <- state`, `education <- cred`, `fullName <- suff`, `headline <- pri_spec`, `mvp_company_name <- facility_name`, `profile_created_at <- source_released`, `profile_last_refreshed_date <- source_released`, `secondary_specialties <- sec_spec_1`, `secondary_specialties <- sec_spec_2`, `secondary_specialties <- sec_spec_3`, `secondary_specialties <- sec_spec_4`, `skills <- pri_spec`, `skills <- sec_spec_1`, `skills <- sec_spec_2`, `skills <- sec_spec_3`, `skills <- sec_spec_4`
- **Wrong or extra (proposed, not in the key):** `certification <- cred`
- **Missed struct fields:** `currentPositions.location <- citytown`, `currentPositions.location <- state`, `currentPositions.raw_title <- pri_spec`, `currentPositions.title <- pri_spec`, `education.i18nEndDate <- grd_yr`, `education.raw_degree <- cred`

## coresignal

Input: Raw CoreSignal member records: coresignal-draup-deliveries/linkedin/member/<month>/*.json.gz. 576 rows in the sample file, 20 sent to Claude, 53 columns. Answer key: 26 (DPD column, source column) pairs, 39 struct fields.

Key entries not scored (the source column is not in this input):
- skills <- ['skills']: not in this input
- causes <- ['volunteering_cares']: not in this input

### rules
- **Missed (in the key, not proposed):** `certification <- certifications`, `country <- country`, `courses <- courses`, `currentPositions <- experience`, `education <- education`, `headline_location <- location`, `honors <- awards`, `languages <- languages`, `linkedin_connections <- connections_count`, `organizations <- organizations`, `pastPositions <- experience`, `patents <- patents`, `profile_created_at <- created_at`, `profile_last_refreshed_date <- updated_at`, `projects <- projects`, `publicLink <- profile_url`, `public_profile_id <- public_profile_id`, `publications <- publications`, `raw_headline <- headline`, `raw_summary <- summary`, `recommendations <- recommendations`, `test_scores <- test_scores`, `volunteering <- volunteering_positions`, `websites <- websites`
- **Missed struct fields:** `certification.authority <- issuer`, `certification.i18nEndDate <- date_to`, `certification.i18nStartDate <- date_from`, `certification.name <- title`, `certification.url <- issuer_url`, `currentPositions.companyName <- company_name`, `currentPositions.i18nEndDate <- date_to`, `currentPositions.i18nStartDate <- date_from`, `currentPositions.location <- location`, `currentPositions.raw_summary <- description`, `currentPositions.raw_title <- title`, `currentPositions.title <- title`, `education.activities_and_societies <- activities_and_societies`, `education.degree_name <- program`, `education.field_of_study <- program`, `education.i18nEndDate <- date_to`, `education.i18nStartDate <- date_from`, `education.raw_degree <- program`, `education.schoolName <- institution`, `education.summary <- description`, `education.website <- institution_url`, `honors.description <- description`, `honors.issuer <- issuer`, `honors.title <- title`, `languages.languageName <- language`, `languages.proficiency <- proficiency`, `organizations.name <- organization`, `organizations.position <- position`, `pastPositions.companyName <- company_name`, `pastPositions.i18nEndDate <- date_to`, `pastPositions.i18nStartDate <- date_from`, `pastPositions.location <- location`, `pastPositions.raw_summary <- description`, `pastPositions.raw_title <- title`, `pastPositions.title <- title`, `volunteering.cause <- cause`, `volunteering.companyName <- organization`, `volunteering.description <- description`, `volunteering.role <- role`
