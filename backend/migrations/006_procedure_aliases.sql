-- 006_procedure_aliases.sql — how people actually ask for these studies.
--
-- A1 of the sprint plan requires that aliases live in a seed file rather than in
-- application code, and the reason is not tidiness. The alias table is the fallback
-- when the language model in A2 is unavailable, which makes it part of the system's
-- defined behaviour rather than a convenience: it has to be reviewable, diffable and
-- citable in the paper, and changing it must not mean shipping a new build of the app.
--
-- The entries are deliberately colloquial. "Scan of my head", "back MRI", "boob
-- squish" — a patient searching for a price is not reading from a referral form, and
-- a matcher that only recognises clinical phrasing fails exactly the users the
-- product exists for.

INSERT OR IGNORE INTO procedure_aliases (procedure_id, alias)
SELECT p.id, a.alias
FROM procedures p
JOIN (
    SELECT '70450' AS code, 'ct scan of my head' AS alias UNION ALL
    SELECT '70450', 'head ct'                             UNION ALL
    SELECT '70450', 'brain ct'                            UNION ALL
    SELECT '70450', 'cat scan of the head'                UNION ALL
    SELECT '70450', 'scan of my head'                     UNION ALL
    SELECT '70450', 'head scan'                           UNION ALL

    SELECT '70553', 'brain mri'                           UNION ALL
    SELECT '70553', 'mri of my brain'                     UNION ALL
    SELECT '70553', 'head mri with dye'                   UNION ALL
    SELECT '70553', 'mri with contrast brain'             UNION ALL

    SELECT '71046', 'chest x ray'                         UNION ALL
    SELECT '71046', 'chest xray'                          UNION ALL
    SELECT '71046', 'x ray of my chest'                   UNION ALL
    SELECT '71046', 'lung x ray'                          UNION ALL
    SELECT '71046', 'chest film'                          UNION ALL

    SELECT '71250', 'chest ct'                            UNION ALL
    SELECT '71250', 'ct of my chest'                      UNION ALL
    SELECT '71250', 'lung ct'                             UNION ALL
    SELECT '71250', 'cat scan of my chest'                UNION ALL

    SELECT '72148', 'back mri'                            UNION ALL
    SELECT '72148', 'mri of my lower back'                UNION ALL
    SELECT '72148', 'lumbar mri'                          UNION ALL
    SELECT '72148', 'spine mri'                           UNION ALL
    SELECT '72148', 'mri for back pain'                   UNION ALL
    SELECT '72148', 'slipped disc scan'                   UNION ALL

    SELECT '73721', 'knee mri'                            UNION ALL
    SELECT '73721', 'mri on my knee'                      UNION ALL
    SELECT '73721', 'mri of my knee'                      UNION ALL
    SELECT '73721', 'leg mri'                             UNION ALL
    SELECT '73721', 'ankle mri'                           UNION ALL
    SELECT '73721', 'hip mri'                             UNION ALL
    SELECT '73721', 'torn meniscus scan'                  UNION ALL
    SELECT '73721', 'acl mri'                             UNION ALL

    SELECT '74177', 'abdominal ct'                        UNION ALL
    SELECT '74177', 'ct of my stomach'                    UNION ALL
    SELECT '74177', 'belly ct'                            UNION ALL
    SELECT '74177', 'ct abdomen pelvis'                   UNION ALL
    SELECT '74177', 'cat scan of my stomach'              UNION ALL
    SELECT '74177', 'appendicitis scan'                   UNION ALL

    SELECT '76700', 'abdominal ultrasound'                UNION ALL
    SELECT '76700', 'ultrasound of my stomach'            UNION ALL
    SELECT '76700', 'belly ultrasound'                    UNION ALL
    SELECT '76700', 'sonogram of my abdomen'              UNION ALL
    SELECT '76700', 'gallbladder ultrasound'              UNION ALL
    SELECT '76700', 'liver ultrasound'                    UNION ALL

    SELECT '77067', 'mammogram'                           UNION ALL
    SELECT '77067', 'breast screening'                    UNION ALL
    SELECT '77067', 'breast x ray'                        UNION ALL
    SELECT '77067', 'screening mammogram'                 UNION ALL
    SELECT '77067', 'boob squish'
) AS a ON a.code = p.code;
