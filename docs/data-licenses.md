# Data Sources and Licenses

## ChEMBL
- Source: https://www.ebi.ac.uk/chembl/
- ChEMBL data is made available under the Creative Commons Attribution-ShareAlike 3.0 Unported License (CC BY-SA 3.0): https://creativecommons.org/licenses/by-sa/3.0/
- ChEMBL web-interface use is subject to EMBL-EBI terms. Confirm applicable release terms before redistribution.
- Record the ChEMBL release version and download date in configuration and display them in reports.
- Official licensing reference: https://chembl.gitbook.io/chembl-interface-documentation/about.md

## DAVIS, KIBA and BindingDB_Kd (Therapeutics Data Commons)

- These three sources are loaded into the served database as well as used for
  training, so the deployed site redistributes their measurements. Each row
  carries its origin in a `source` column and the interface names it in the
  table, so no measurement is presented as a ChEMBL record.
- Source: https://tdcommons.ai/multi_pred_tasks/dti/ , distributed through Harvard Dataverse: https://dataverse.harvard.edu/dataset.xhtml?persistentId=doi:10.7910/DVN/21LKWG
- Local copies live in `backend/data/tdc/` and are consumed by `scripts/train_tdc_baseline.py` and `scripts/build_activity_dataset.py`.
- DAVIS and BindingDB_Kd affinities are Kd in nM. A value of exactly 10,000 nM is the "no binding detected" censoring floor, not a measured Kd.
- BindingDB is made available by the BindingDB project: https://www.bindingdb.org/ . Confirm its reuse terms before redistribution.
- Record the download date and the Dataverse file id, both of which are stored in `backend/models/baseline/metrics.json`.

## Tox21 / MoleculeNet
- Source: https://moleculenet.org/
- The model is exploratory and dataset licensing/attribution must be verified before redistribution.

## RCSB PDB
- Source: https://www.rcsb.org/
- PDB structures are used for illustrative visualization only.
- Which entry a target shows is taken from that target's UniProt cross
  references by `scripts/fill_target_structures.py`; only the four-character
  code is stored, and the coordinates are fetched from RCSB by the browser when
  the viewer is opened.

## UniProt
- Source: https://www.uniprot.org/ , API at https://rest.uniprot.org/
- Used for target metadata and, by `scripts/fetch_chembl_activities.py`, to resolve ChEMBL target ids to amino-acid sequences through UniProt's ChEMBL cross references.
- UniProtKB data is available under the Creative Commons Attribution 4.0 International License (CC BY 4.0): https://www.uniprot.org/help/license
- Verify attribution and reuse terms before redistribution.

## EMBL-EBI sequence similarity search (BLAST)
- Service: https://www.ebi.ac.uk/Tools/services/rest/ncbiblast
- Used once, by `scripts/identify_unnamed_targets.py`, to identify the BindingDB
  target constructs that carry no accession. Only the target's amino-acid
  sequence is sent; the results are cached in the repository so the service is
  not called again on a rebuild.
- EMBL-EBI's terms of use apply: https://www.ebi.ac.uk/about/terms-of-use
