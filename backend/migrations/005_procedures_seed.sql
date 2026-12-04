-- 005_procedures_seed.sql — the diagnostic imaging procedures of the MVP.
--
-- Nine, where the sprint plan said eight: 71250 (CT chest without contrast) was added
-- because it pairs with 74177 to show the same modality at two price points, which
-- the comparison screen needs in order to be interesting.
--
-- Chosen to span five modalities and the three things that make imaging prices hard
-- to compare: contrast variants of the same study (70450 vs 70553), the same modality
-- across very different price points (71046 vs 72148), and a preventive service that
-- many plans cover at no cost share (77067), which exercises the copay-only and
-- zero-cost paths of the engine.
--
-- Codes are CPT, which is what the machine-readable files key on for outpatient
-- imaging. They are stable, nationally defined, and the same code at two hospitals
-- genuinely is the same study — which is the premise the comparison rests on.

INSERT OR IGNORE INTO procedures
    (code, code_type, name, plain_name, modality, body_part, contrast)
VALUES
    ('70450', 'CPT',
     'CT head or brain, without contrast material',
     'CT scan of the head',
     'CT', 'Head', 'without'),

    ('70553', 'CPT',
     'MRI brain, without contrast material followed by contrast material',
     'MRI of the brain, with and without dye',
     'MRI', 'Head', 'both'),

    ('71046', 'CPT',
     'Radiologic examination, chest, 2 views',
     'Chest X-ray',
     'X-ray', 'Chest', NULL),

    ('71250', 'CPT',
     'CT thorax, without contrast material',
     'CT scan of the chest',
     'CT', 'Chest', 'without'),

    ('72148', 'CPT',
     'MRI spinal canal and contents, lumbar, without contrast material',
     'MRI of the lower back',
     'MRI', 'Spine', 'without'),

    ('73721', 'CPT',
     'MRI any joint of lower extremity, without contrast material',
     'MRI of the knee',
     'MRI', 'Knee', 'without'),

    ('74177', 'CPT',
     'CT abdomen and pelvis, with contrast material',
     'CT scan of the abdomen and pelvis, with dye',
     'CT', 'Abdomen', 'with'),

    ('76700', 'CPT',
     'Ultrasound, abdominal, real time with image documentation, complete',
     'Abdominal ultrasound',
     'Ultrasound', 'Abdomen', NULL),

    ('77067', 'CPT',
     'Screening mammography, bilateral, with computer-aided detection',
     'Screening mammogram',
     'Mammography', 'Breast', NULL);
