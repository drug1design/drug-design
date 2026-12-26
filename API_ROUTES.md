# FastAPI routes

The running application is defined in `backend/app/main.py`; every route is registered directly on that app. The route shapes below follow it.

| Method | Full path | Query/path parameters | Request body | Response shape |
|---|---|---|---|---|
| GET | `/health` | None | — | `{status, layer, version}` |
| GET | `/api/health` | None | — | `{status, app_version, evidence_confidence_formula_version}` |
| POST | `/api/auth/register` | None | `{email, password}` | `{id, email}`; sets session cookie; 201 |
| POST | `/api/auth/login` | None | `{email, password}` | `{id, email}`; sets session cookie |
| POST | `/api/auth/logout` | None | — | `{status}`; clears session cookie |
| GET | `/api/account/me` | Session cookie | — | `{id, email}`; 401 if unauthorized |
| GET | `/api/stats` | None | — | `{proteins, compounds, activities, activities_with_pchembl, assay_types[], standard_types[], sources:[{source, activities, proteins, compounds}]}` |
| GET | `/api/proteins` | `q?`, `limit` (1–300, default 25), `offset` (default 0) | — | `{total, limit, offset, items:[{chembl_id,name,organism,target_type,uniprot_id,pdb_id,fasta,activity_count}]}` |
| GET | `/api/proteins/{chembl_id}` | `chembl_id` path | — | Protein fields plus `activity_count` |
| GET | `/api/proteins/{chembl_id}/top-ligands` | `chembl_id`, `limit` (1–100, default 20) | — | Array of `{chembl_id,name,smiles,pchembl_value,standard_type,standard_value,standard_units,assay_chembl_id,pdb,evidence_confidence}` |
| GET | `/api/report/target/{target_id}` | `target_id`, `lang` (`en` or `ar`, default `en`) | — | Target report object; 404 if target not found |
| GET | `/api/compounds` | `q?`, `limit` (1–300, default 25), `offset` (default 0) | — | `{total,limit,offset,items:[compound database fields plus lipinski,tpsa]}` |
| GET | `/api/compounds/{chembl_id}` | `chembl_id` path | — | Compound database fields plus RDKit descriptors, `lipinski`, `activity_count` |
| GET | `/api/activities` | `compound?`, `protein?`, `standard_type?`, `source?`, `q?`, `min_pchembl?`, `limit` (1–100, default 25), `offset` (default 0) | — | `{total,limit,offset,items:[activity fields plus compound/protein fields and evidence_confidence]}` |
| POST | `/api/predict` | Optional `min_confidence` (`high`,`medium`,`low`), `exclude_single_measurement` | `{input_type, value, top_n?, min_confidence?, exclude_single_measurement?}` | `{results:[{name,chembl_id,smiles,predicted_affinity,dl_probability,ml_probability,prediction_source,vina_score,pdb,uncertainty,evidence_confidence,evidence_label}], model}`. Current source may be historical ChEMBL ranking, as marked in each result. |
| POST | `/api/batch-predict` | Optional `min_confidence`, `exclude_single_measurement` | `{compounds:[string], protein?, top_n?, min_confidence?, exclude_single_measurement?}` | `{results:[compound evidence lookup rows], unresolved[], count, model, caveat}` |
| GET | `/api/baseline/status` | None | — | `{available,datasets}` or unavailable metadata |
| POST | `/api/baseline/predict` | None | `{dataset: davis\|kiba\|bindingdb_kd, target_sequence, smiles[]}` | `{dataset,affinity_scale,feature_spec,results[]}`; 422/503 on invalid or unavailable model |
| GET | `/api/model/status` | None | — | Model availability, served-model metrics, activity classifier, chemistry tools, docking and ADMET status |
| GET | `/api/activity/status` | None | — | `{available,type,task,metrics}` for the measured-activity classifier |
| POST | `/api/activity/classify` | None | `{target_sequence, smiles[]}` | `{task,model,holdout_roc_auc,results[]}` with a per-compound active probability; 422/503 on invalid or unavailable model |
| GET | `/api/evidence` | None | — | `{dataset,model_card,evidence_confidence,limitations[]}` |
| GET | `/api/evidence-confidence` | Required `compound_id`, `target_id` | — | IDs plus confidence score/level, measurements, sources, assay types, flags and components |
| GET | `/api/quality` | None | — | Compound/activity counts, missing-SMILES and pChEMBL rates, duplicate-pair count, assay types and year distribution |
| GET | `/api/similar/{chembl_id}` | `chembl_id`, `limit` (1–50, default 10) | — | `{method,available,reason,rdkit_available,candidate_count,skipped_invalid_candidates,items[]}` |
| GET | `/api/compare` | Required `compound`, `protein` | — | Experimental pair fields, record count, mean/max/min pChEMBL, spread, evidence level and null model fields |
| POST | `/api/admet` | None | `{smiles}` | Tox21 inference object when available; otherwise structured 404/503 error |
| GET | `/api/features` | None | — | `{ENABLE_TOX21, TOX21_AVAILABLE}` |

List endpoints use pagination and return `items` arrays. Errors use FastAPI's `{detail: ...}` response convention (some validation details are nested objects).
