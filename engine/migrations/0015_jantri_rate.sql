-- Jantri rates exactly as the calculator shows them (j1 Jantry1, j2 Jantry2, c1 Construction1). Unit is not labelled
-- by the page (calculator area is Sq.Mt, so likely rupees per sq m); stored as shown, as text.
CREATE TABLE jantri_rate (
    node_id        text        NOT NULL REFERENCES jantri_node (node_id) ON DELETE CASCADE,
    type_code      text        NOT NULL,
    type_text      text        NOT NULL,
    landtype_code  text        NOT NULL,
    landtype_text  text        NOT NULL,
    survey_code    text        NOT NULL,
    survey_count   integer     NOT NULL,
    j1             text        NOT NULL,
    j2             text        NOT NULL,
    c1             text        NOT NULL,
    article_code   text        NOT NULL,
    observed_at    timestamptz NOT NULL,
    PRIMARY KEY (node_id, type_code, landtype_code, survey_code)
);
