"""Default microbiology lists (decision 056): STARTING POINTS a lab copies once and then
owns, like the default reference ranges (decision 028).

The organisms are those most often isolated in routine clinical microbiology. The
antibiotics and panels follow common first-line and reserve choices for each group;
which agents a lab tests, and how it reads zones or MICs, follows its own standard
(CLSI or EUCAST) and its local formulary. The Manager edits all of it on the
"Organisms and antibiotics" page; nothing here is used until it is copied in.
"""

from typing import Final

# (name, Gram reaction: 'pos', 'neg' or 'n/a')
ORGANISMS: Final[tuple[tuple[str, str], ...]] = (
    ("Escherichia coli", "neg"),
    ("Klebsiella pneumoniae", "neg"),
    ("Klebsiella oxytoca", "neg"),
    ("Proteus mirabilis", "neg"),
    ("Proteus vulgaris", "neg"),
    ("Pseudomonas aeruginosa", "neg"),
    ("Enterobacter cloacae", "neg"),
    ("Citrobacter freundii", "neg"),
    ("Serratia marcescens", "neg"),
    ("Morganella morganii", "neg"),
    ("Acinetobacter baumannii", "neg"),
    ("Salmonella Typhi", "neg"),
    ("Salmonella species", "neg"),
    ("Shigella species", "neg"),
    ("Neisseria gonorrhoeae", "neg"),
    ("Haemophilus influenzae", "neg"),
    ("Staphylococcus aureus", "pos"),
    ("Coagulase-negative staphylococci", "pos"),
    ("Streptococcus pyogenes", "pos"),
    ("Streptococcus agalactiae", "pos"),
    ("Streptococcus pneumoniae", "pos"),
    ("Viridans streptococci", "pos"),
    ("Enterococcus faecalis", "pos"),
    ("Enterococcus faecium", "pos"),
    ("Candida albicans", "n/a"),
    ("Candida species (non-albicans)", "n/a"),
)

# (name, class)
ANTIBIOTICS: Final[tuple[tuple[str, str], ...]] = (
    ("Ampicillin", "Penicillins"),
    ("Penicillin", "Penicillins"),
    ("Amoxicillin-clavulanate", "Penicillins with a beta-lactamase inhibitor"),
    ("Piperacillin-tazobactam", "Penicillins with a beta-lactamase inhibitor"),
    ("Cefoxitin", "Cephalosporins"),
    ("Cefuroxime", "Cephalosporins"),
    ("Ceftriaxone", "Cephalosporins"),
    ("Cefotaxime", "Cephalosporins"),
    ("Ceftazidime", "Cephalosporins"),
    ("Cefepime", "Cephalosporins"),
    ("Imipenem", "Carbapenems"),
    ("Meropenem", "Carbapenems"),
    ("Ertapenem", "Carbapenems"),
    ("Gentamicin", "Aminoglycosides"),
    ("Amikacin", "Aminoglycosides"),
    ("Ciprofloxacin", "Fluoroquinolones"),
    ("Levofloxacin", "Fluoroquinolones"),
    ("Ofloxacin", "Fluoroquinolones"),
    ("Nitrofurantoin", "Nitrofurans"),
    ("Fosfomycin", "Phosphonic acids"),
    ("Trimethoprim-sulfamethoxazole", "Folate pathway inhibitors"),
    ("Erythromycin", "Macrolides"),
    ("Azithromycin", "Macrolides"),
    ("Clindamycin", "Lincosamides"),
    ("Vancomycin", "Glycopeptides"),
    ("Linezolid", "Oxazolidinones"),
    ("Tetracycline", "Tetracyclines"),
    ("Doxycycline", "Tetracyclines"),
    ("Chloramphenicol", "Phenicols"),
    ("Colistin", "Polymyxins"),
)

# (panel name, antibiotics in the order the bench reads them)
PANELS: Final[tuple[tuple[str, tuple[str, ...]], ...]] = (
    (
        "Urine, Gram-negative",
        (
            "Ampicillin",
            "Amoxicillin-clavulanate",
            "Cefuroxime",
            "Ceftriaxone",
            "Ciprofloxacin",
            "Gentamicin",
            "Nitrofurantoin",
            "Fosfomycin",
            "Trimethoprim-sulfamethoxazole",
            "Meropenem",
        ),
    ),
    (
        "Gram-negative",
        (
            "Amoxicillin-clavulanate",
            "Ceftriaxone",
            "Ceftazidime",
            "Cefepime",
            "Piperacillin-tazobactam",
            "Meropenem",
            "Gentamicin",
            "Amikacin",
            "Ciprofloxacin",
            "Trimethoprim-sulfamethoxazole",
        ),
    ),
    (
        "Pseudomonas",
        (
            "Piperacillin-tazobactam",
            "Ceftazidime",
            "Cefepime",
            "Imipenem",
            "Meropenem",
            "Gentamicin",
            "Amikacin",
            "Ciprofloxacin",
            "Colistin",
        ),
    ),
    (
        "Gram-positive",
        (
            "Penicillin",
            "Cefoxitin",
            "Erythromycin",
            "Clindamycin",
            "Trimethoprim-sulfamethoxazole",
            "Gentamicin",
            "Ciprofloxacin",
            "Tetracycline",
            "Vancomycin",
            "Linezolid",
        ),
    ),
)
