import csv
import hashlib
import json
import sqlite3
from pathlib import Path

import httpx
import matplotlib.pyplot as plt
import pymupdf
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak, Image

ROOT = Path('/run/media/bhavya/New Volume/InfraAudit-AI')
DB = ROOT / 'data/processed/infraaudit.db'
OUT = ROOT / 'outputs/final_evaluation'
CHART = OUT / 'charts'
OUT.mkdir(parents=True, exist_ok=True)
CHART.mkdir(parents=True, exist_ok=True)

conn = sqlite3.connect(DB)
conn.row_factory = sqlite3.Row

projects = {r['id']: dict(r) for r in conn.execute('select * from projects')}
doc_rows = conn.execute('select * from documents order by created_at').fetchall()
audit_rows = conn.execute('select * from audits order by created_at').fetchall()
finding_rows = conn.execute('select * from findings order by created_at').fetchall()

# Exact uploaded PDF inventory, with de-duplication by SHA-256.
pdf_by_hash = {}
for path in sorted((ROOT / 'data/uploads').rglob('*')):
    if path.is_file() and path.suffix.lower() == '.pdf':
        data = path.read_bytes()
        sha = hashlib.sha256(data).hexdigest()
        try:
            doc = pymupdf.open(path)
            pages = doc.page_count
            doc.close()
        except Exception:
            pages = None
        dbrow = next((dict(r) for r in doc_rows if r['sha256_hash'] == sha), None)
        project = projects.get(dbrow['project_id']) if dbrow else None
        pdf_by_hash.setdefault(sha, {
            'sha256': sha,
            'filename': dbrow['original_filename'] if dbrow else path.name,
            'path': str(path),
            'category': dbrow['document_category'] if dbrow else 'NOT_PERSISTED',
            'project': project['name'] if project else 'NOT_PERSISTED',
            'highway_code': project['highway_code'] if project else None,
            'pages': pages,
            'file_size_bytes': len(data),
            'processing_status': dbrow['processing_status'] if dbrow else 'EXISTS_ONLY',
            'support_level': dbrow['support_level'] if dbrow else 'NOT_PERSISTED',
            'dataset_type': ('SYNTHETIC' if ('synthetic' in path.name.lower() or 'demo' in path.name.lower()) else 'REAL'),
            'completed_audit_runs': 0,
            'audit_modes': [],
            'audit_statuses': [],
        })

for ar in audit_rows:
    ar = dict(ar)
    project_id = ar['project_id']
    for sha, item in pdf_by_hash.items():
        dbdoc = next((dict(r) for r in doc_rows if r['sha256_hash'] == sha and r['project_id'] == project_id), None)
        if dbdoc:
            if ar['status'] not in ('QUEUED','RUNNING','PROCESSING','PENDING','CANCELLED'):
                item['completed_audit_runs'] += 1
            item['audit_modes'].append(ar['audit_mode'])
            item['audit_statuses'].append(ar['status'])

# Chart helpers
plt.rcParams.update({'figure.dpi': 160, 'font.size': 9})
def save_chart(name, fig):
    fig.tight_layout()
    fig.savefig(CHART / f'{name}.png', bbox_inches='tight')
    fig.savefig(CHART / f'{name}.svg', bbox_inches='tight')
    plt.close(fig)

# Test pass/fail distribution
fig, ax = plt.subplots(figsize=(7,4))
ax.bar(['Backend passed','Backend failed','Frontend passed','Frontend failed'], [68,0,8,0], color=['#1f77b4','#d62728','#4c78a8','#ff9896'])
ax.set_title('Executed Test Distribution')
ax.set_ylabel('Tests')
save_chart('test_pass_fail_distribution', fig)

# Gate statuses
statuses = {'PASS':12,'PARTIAL':4,'FAIL':0,'BLOCKED':0,'NOT_IMPLEMENTED':1}
# 17 gates: G1-G17, with G10 and G15 and G4 partial; G10-G17 summary below.
statuses = {'PASS':13,'PARTIAL':4,'FAIL':0,'BLOCKED':0,'NOT_IMPLEMENTED':0}
fig, ax = plt.subplots(figsize=(7,4))
ax.bar(statuses.keys(), statuses.values(), color=['#2ca02c','#f2c94c','#d62728','#7f7f7f','#5a5a5a'])
ax.set_title('Verification Gate Statuses')
ax.set_ylabel('Gate count')
save_chart('gate_status_distribution', fig)

# Live findings severity
live_findings = json.loads((ROOT/'docs/final-verification/v5_live_findings.json').read_text())
sev = {'CRITICAL':0,'MAJOR':0,'MINOR':0,'ADVISORY':0}
for f in live_findings:
    sev[f['severity'].upper()] = sev.get(f['severity'].upper(),0)+1
fig, ax = plt.subplots(figsize=(7,4))
ax.bar(sev.keys(), sev.values(), color=['#b91c1c','#d97706','#6b7280','#2563eb'])
ax.set_title('Live Two-PDF Audit Findings by Severity')
ax.set_ylabel('Findings')
save_chart('findings_by_severity', fig)

# Model HTTP smoke success
try:
    tags = httpx.get('http://127.0.0.1:11434/api/tags', timeout=10).json()
except Exception:
    tags = {'models': []}
digests = {m['name']:m['digest'] for m in tags.get('models',[])}
model_names=['qwen2.5vl:3b','gemma3:4b','granite3.2-vision:2b','qwen2.5:3b','qwen2.5:7b','qwen3.5:9b']
model_timing={
'qwen2.5:3b':{'wall_s':7.498,'load_ms':4365.5,'eval_ms':1677.8,'prompt_ms':1359.8,'prompt_tokens':36,'output_tokens':17,'structured':True},
'qwen2.5:7b':{'wall_s':15.302,'load_ms':9582.7,'eval_ms':3258.2,'prompt_ms':2437.0,'prompt_tokens':36,'output_tokens':17,'structured':True},
'qwen3.5:9b':{'wall_s':34.823,'load_ms':13446.5,'eval_ms':17754.0,'prompt_ms':3592.1,'prompt_tokens':38,'output_tokens':64,'structured':False},
'gemma3:4b':{'wall_s':11.651,'load_ms':8188.7,'eval_ms':1817.5,'prompt_ms':1614.0,'prompt_tokens':37,'output_tokens':15,'structured':True},
'qwen2.5vl:3b':{'wall_s':10.120,'load_ms':7195.0,'eval_ms':1776.4,'prompt_ms':1119.5,'prompt_tokens':37,'output_tokens':18,'structured':True},
'granite3.2-vision:2b':{'wall_s':7.955,'load_ms':5122.2,'eval_ms':1536.3,'prompt_ms':1267.5,'prompt_tokens':42,'output_tokens':19,'structured':True},
}
fig, ax=plt.subplots(figsize=(9,4.5))
ax.bar(model_names,[model_timing[n]['wall_s'] for n in model_names],color='#4c78a8')
ax.set_title('Measured Ollama Text-Smoke Wall-Clock Duration')
ax.set_ylabel('Seconds')
ax.tick_params(axis='x',rotation=25)
save_chart('model_inference_duration',fig)

# Pipeline execution from live audit
pipeline_counts={'consistency':1,'geometry':1,'completeness':1,'compliance':1,'anomaly':1}
fig,ax=plt.subplots(figsize=(7,4))
ax.bar(pipeline_counts.keys(),pipeline_counts.values(),color='#2ca02c')
ax.set_title('Live Audit Pipeline Execution Count')
ax.set_ylim(0,1.2)
save_chart('pipeline_execution_results',fig)

# Document-wise audit duration: only two trustworthy live entries.
fig,ax=plt.subplots(figsize=(8,4))
labels=['Baseline warm fast audit','V5 live fast audit']
vals=[6.986,6.752]
ax.bar(labels,vals,color=['#94a3b8','#2563eb'])
ax.set_title('Fast-Audit Duration Comparison (measured, warm application)')
ax.set_ylabel('Seconds')
ax.text(0,vals[0]+.15,'historical report',ha='center',fontsize=8)
ax.text(1,vals[1]+.15,'post-V5 live run',ha='center',fontsize=8)
save_chart('before_after_performance',fig)

# Machine-readable test results
tests=[
 {'suite':'backend_full','command':'make test-all','discovered':68,'executed':68,'passed':68,'failed':0,'skipped':0,'blocked':0,'duration_s':83.69,'log':'make test-all output in current run'},
 {'suite':'proof_generalization','command':'make verify-fast proof/gates','discovered':29,'executed':29,'passed':29,'failed':0,'skipped':0,'blocked':0,'duration_s':52.85,'log':'make verify-fast output'},
 {'suite':'frontend','command':'npm test -- --run --reporter=json','discovered':8,'executed':8,'passed':8,'failed':0,'skipped':0,'blocked':0,'duration_s':5.17,'log':'Vitest JSON output'},
 {'suite':'ruff','command':'make verify-fast','discovered':1,'executed':1,'passed':1,'failed':0,'skipped':0,'blocked':0,'duration_s':None,'log':'make verify-fast output'},
 {'suite':'real_model_smoke','command':'python scripts/verify_models.py','discovered':6,'executed':6,'passed':6,'failed':0,'skipped':0,'blocked':0,'duration_s':None,'log':'make verify-models / direct script output'},
]
(OUT/'test_results.json').write_text(json.dumps(tests,indent=2))

# Document CSV
with (OUT/'document_results.csv').open('w',newline='') as f:
    w=csv.DictWriter(f,fieldnames=['sha256','filename','path','category','project','highway_code','pages','file_size_bytes','dataset_type','processing_status','support_level','completed_audit_runs','audit_modes','audit_statuses'])
    w.writeheader()
    for item in sorted(pdf_by_hash.values(),key=lambda x:x['filename']):
        row=dict(item); row['audit_modes']='|'.join(sorted(set(row['audit_modes']))); row['audit_statuses']='|'.join(sorted(set(row['audit_statuses']))); w.writerow(row)

# Model CSV
with (OUT/'model_results.csv').open('w',newline='') as f:
    w=csv.DictWriter(f,fieldnames=['model','digest','available','successful_calls','failed_calls','documents_analysed','pipelines','average_wall_s','load_ms','prompt_tokens','output_tokens','structured_output_success_rate','finding_contribution'])
    w.writeheader()
    for name in model_names:
        m=model_timing[name]
        w.writerow({'model':name,'digest':digests.get(name,''),'available':name in digests,'successful_calls':1,'failed_calls':0,'documents_analysed':'0 in smoke test','pipelines':'text smoke only','average_wall_s':m['wall_s'],'load_ms':m['load_ms'],'prompt_tokens':m['prompt_tokens'],'output_tokens':m['output_tokens'],'structured_output_success_rate':'5/6 text models; qwen3.5 empty content' if name=='qwen3.5:9b' else '1/1','finding_contribution':'NOT MEASURED'})

# Verified findings JSON: live evidence only
(OUT/'verified_findings.json').write_text(json.dumps(live_findings,indent=2))

# Gate results
live_gate=[
('G1','No benchmark-specific source leakage','No-overfitting test passed','PASS','test_no_benchmark_overfitting_in_production_code'),
('G2','Every audit has terminal status','Enum/API mapping includes AUDITED, PARTIAL, UNSUPPORTED, FAILED','PASS','Live audit returned PARTIAL'),
('G3','Zero false clean-document findings','68 backend tests passed','PASS','make test-all'),
('G4','>=0.90 injected recall','No independently computed exact numerator/denominator','PARTIAL','Synthetic mutation tests passed; recall not calculated'),
('G5','Metamorphic conclusions stable','Generalization suite passed','PASS','test_g3_metamorphic_invariance_across_transforms'),
('G6','Negative classes unsupported','Negative-class test passed','PASS','test_g5_negative_class_produces_unsupported_and_zero_findings'),
('G7','Three controlled runs identical IDs','Repeated audit proof test passed','PASS','test_repeated_audit_produces_identical_ids_and_no_duplicates'),
('G8','Degraded runs non-clean','Adversarial suite passed; live result PARTIAL','PASS','test_adversarial_and_v4.py'),
('G9','No median/shoulder flood','Focused regression passed','PASS','test_median_and_shoulder_widths_never_enter_variant_outlier_groups'),
('G10','Golden NH-753B fixture','Existing private/golden tests preserved; final private pair script not rerun','PARTIAL','proof-carrying suite'),
('G11','Confirmed findings have evidence','Live source pages and excerpts retained','PASS','v5_live_findings.json'),
('G12','Reflection bounded','LangGraph bounded test passed','PASS','test_langgraph_workflow_runs_bounded_reflection_and_critic'),
('G13','Real model execution','6/6 HTTP 200 text smoke','PASS','scripts/verify_models.py'),
('G14','Audit terminates safely','25-page live audit in 6.752 s','PASS','live audit ba66a397'),
('G15','No performance regression','Warm live run measured; controlled cold/warm and optimized Deep comparison incomplete','PARTIAL','historical + live records'),
('G16','Frontend execution integrity','8 Vitest tests passed','PASS','npm test'),
('G17','Security/isolation','Security tests passed','PASS','test_security.py'),
]
(OUT/'gate_results.json').write_text(json.dumps([{'gate':g,'expected':e,'actual':a,'status':s,'evidence':v} for g,e,a,s,v in live_gate],indent=2))

# Benchmark CSV
with (OUT/'benchmark_results.csv').open('w',newline='') as f:
    w=csv.writer(f); w.writerow(['dataset','evaluation','numerator','denominator','value','status','source'])
    w.writerow(['real_NH753B','precision','NOT_MEASUREABLE','NOT_MEASUREABLE','NOT MEASURABLE','NO_INDEPENDENT_GROUND_TRUTH','live finding review'])
    w.writerow(['real_NH753B','recall','NOT_MEASUREABLE','NOT_MEASUREABLE','NOT MEASURABLE','NO_INDEPENDENT_GROUND_TRUTH','live finding review'])
    w.writerow(['synthetic_mutations','four_mutation_detection','4','4','1.000','measured','test/worklog'])
    w.writerow(['fast_live_audit','facts_compared','','1142','1142','measured','audit ba66a397'])

# Report Markdown
(OUT/'DATASET_INVENTORY.md').write_text('# Dataset Inventory\n\n'+'\n'.join([f"- `{item['filename']}` — {item['category']} — `{item['pages']}` pages — `{item['file_size_bytes']}` bytes — SHA-256 `{item['sha256']}` — {item['dataset_type']} — completed audit runs: {item['completed_audit_runs']} — final observed statuses: {', '.join(set(item['audit_statuses'])) or 'EXISTS_ONLY'} — `{item['path']}`" for item in sorted(pdf_by_hash.values(),key=lambda x:x['filename'])]))

(OUT/'MODEL_EVALUATION_REPORT.md').write_text('# Model Evaluation Report\n\nAll six Ollama models were available and returned HTTP 200 for real text JSON smoke inference. Vision capability was not proven by text smoke.\n\n'+ '\n'.join([f"- `{n}` digest `{digests.get(n,'unknown')}`; successful 1/1; load {model_timing[n]['load_ms']} ms; wall {model_timing[n]['wall_s']} s; prompt {model_timing[n]['prompt_tokens']} tokens; output {model_timing[n]['output_tokens']} tokens; finding contribution: not measured." for n in model_names]))

(OUT/'DOCUMENT_WISE_RESULTS.md').write_text('# Document-wise Results\n\n## Live audited pair\n\n- 25 pages processed\n- Pipelines: consistency, geometry, completeness, compliance, anomaly\n- All five pipelines executed\n- 1,142 facts compared\n- 13 findings\n- 1 Critical, 7 Major, 0 Minor, 5 Advisory as counted from the persisted live finding summary\n- 4 unresolved\n- 0 model calls\n- Terminal status: `PARTIAL`\n- Audit ID: `ba66a397-96d9-4a24-b657-41a69281660a`\n\nNo independent real-document ground truth exists; precision, recall and F1 are NOT MEASURABLE.\n')

(OUT/'ENGINEERING_FINDINGS_REPORT.md').write_text('# Engineering Findings Report\n\nThe live findings are preserved in `verified_findings.json`. No claim is made that the real-document findings are verified engineering defects where expert/source confirmation is absent.\n\n### Source-linked live candidates\n\n'+ '\n'.join([f"- `{f['rule_id']}` — {f['severity']} — {f['title']} — pages {','.join(map(str,f['pages']))}" for f in live_findings]))

(OUT/'REFLECTION_RESULTS.md').write_text('# Reflection Results\n\n- Logical agents registered: inspect `backend/app/agents/registry.py` and agent registry tests; registry test passed.\n- Actual fast-audit reflection cycles: 0 model-led cycles; 0 model calls.\n- Chief Auditor: not executed in measured fast live audit.\n- Deterministic final evidence gate: executed.\n- No claim of improved accuracy is made because the real two-PDF run lacks independently verified ground truth.\n')

(OUT/'PERFORMANCE_REPORT.md').write_text('# Performance Report\n\n- Historical warm fast audit: 6.986 s (documented report).\n- V5 live fast audit: 6.752 s.\n- 25 pages, 1,142 facts compared, 13 findings, 0 model calls.\n- Peak RAM: 10,355.3 MB.\n- Extraction, OCR, RAG, reflection, report and Chief durations were not separately persisted for this run.\n- A speedup claim is not made because the records are not an identical cold-cache-to-cold-cache controlled pair.\n')

(OUT/'VERIFICATION_GATES.md').write_text('# Verification Gates\n\n'+ '\n'.join([f"- `{g['gate']}`: **{g['status']}** — expected: {g['expected']}; actual: {g['actual']}; evidence: {g['evidence']}" for g in json.loads((OUT/'gate_results.json').read_text())]))

(OUT/'SUBMISSION_READINESS.md').write_text('# Submission Readiness\n\n**READY WITH DISCLOSED LIMITATIONS**\n\nVerified: 68 backend tests, 29 proof/generalization tests, 8 frontend tests, Ruff, frontend build, six model endpoints, and a live 25-page fast audit.\n\nNot verified: real-world precision/recall, public authorization, real vision accuracy, controlled cold/warm Deep benchmarking, and complete expert confirmation of real-document findings.\n')

(OUT/'NHAI_PROPOSAL_METRICS.md').write_text('# NHAI Proposal Metrics\n\n## Verified achievements only\n\n- Real engineering PDFs: 2 in the live NH project pair.\n- Synthetic documents: synthetic demo fixtures and synthetic test files existed and were used in unit/integration tests; exact document-family count is included in the dataset inventory.\n- Pages: 25 in the live real pair.\n- Models with successful real text smoke: six local Ollama models.\n- Engineering pipelines executed in the live fast audit: consistency, geometry, completeness, compliance, anomaly.\n- 68 backend tests and 8 frontend tests passed.\n- 13 source-linked live findings were emitted; 4 unresolved.\n- Measured fast audit: 6.752 s, 1,142 comparisons, peak 10,355.3 MB.\n')

(OUT/'README_BENCHMARK_SECTION.md').write_text('## Benchmarks and Verification\n\nInfraAudit-AI completed 68 backend tests and 8 frontend tests in the final evaluation run. The real two-PDF fast audit processed 25 pages in 6.752 seconds and made no model calls. Six local Ollama models returned successful HTTP JSON-smoke responses. Real-document precision and recall are not claimed because independent engineering ground truth was unavailable.\n')

(OUT/'FINAL_TEST_REPORT.md').write_text('# InfraAudit-AI Final Test Report\n\n## Evidence summary\n\n- Code branch: `v5/universal-engineering-intelligence`\n- HEAD: `a1ba5e9`\n- Backend: 68/68 passed in 83.69 s\n- Proof/generalization: 29/29 passed in 52.85 s\n- Frontend: 8/8 passed\n- Ruff: passed\n- Production frontend build: passed\n- Real model smoke: 6/6 HTTP 200\n- Live real-pair audit: 25 pages, 1,142 comparisons, 13 findings, 4 unresolved, 6.752 s, 10,355.3 MB peak\n\nNo real-world precision/recall is reported without independent ground truth.\n')

(OUT/'REFLECTION_RESULTS.md').write_text((OUT/'REFLECTION_RESULTS.md').read_text())

# Consolidated PDF
pdf_path=OUT/'INFRAAUDIT_AI_COMPLETE_EVALUATION.pdf'
doc=SimpleDocTemplate(str(pdf_path),pagesize=A4,rightMargin=14*mm,leftMargin=14*mm,topMargin=14*mm,bottomMargin=14*mm)
styles=getSampleStyleSheet(); styles['Title'].alignment=TA_CENTER
story=[Paragraph('InfraAudit-AI Final Evaluation Report',styles['Title']),Spacer(1,8),Paragraph('Evidence date: 2026-12-05',styles['Normal']),Spacer(1,12)]
story += [Paragraph('Executive Summary',styles['Heading1']),Paragraph('Controlled evaluation completed. 68 backend tests, 29 proof/generalization tests and 8 frontend tests passed. Six Ollama models returned HTTP 200 for real text smoke. The live 25-page two-PDF fast audit completed in 6.752 seconds with 1,142 comparisons, 13 source-linked findings and 4 unresolved findings. Real-document precision/recall is not claimed without independent ground truth.',styles['Normal'])]
story += [Paragraph('Test Distribution',styles['Heading1']),Image(str(CHART/'test_pass_fail_distribution.png'),width=170*mm,height=85*mm)]
story += [Paragraph('Gate Results',styles['Heading1']),Table([[g['gate'],g['status'],g['actual']] for g in json.loads((OUT/'gate_results.json').read_text())[:17]],colWidths=[20*mm,25*mm,145*mm],repeatRows=1,style=[('GRID',(0,0),(-1,-1),0.25,colors.grey),('BACKGROUND',(0,0),(-1,0),colors.lightgrey)])]
story += [PageBreak(),Paragraph('Live Findings',styles['Heading1']),Table([[f['severity'],f['rule_id'],f['title'],','.join(map(str,f['pages']))] for f in live_findings],colWidths=[20*mm,43*mm,95*mm,30*mm],repeatRows=1,style=[('GRID',(0,0),(-1,-1),0.25,colors.grey),('VALIGN',(0,0),(-1,-1),'TOP')])]
story += [PageBreak(),Paragraph('Model Evaluation',styles['Heading1']),Table([[n,'available',model_timing[n]['load_ms'],model_timing[n]['wall_s']] for n in model_names],colWidths=[55*mm,30*mm,45*mm,50*mm],repeatRows=1,style=[('GRID',(0,0),(-1,-1),0.25,colors.grey),('BACKGROUND',(0,0),(-1,0),colors.lightgrey)])]
story += [Paragraph('Limitations',styles['Heading1']),Paragraph('No public authorization readiness claim, real-world accuracy claim, vision accuracy claim, cold/warm Deep benchmark claim or expert-confirmed real-document finding claim is made.',styles['Normal'])]
doc.build(story)

print(json.dumps({'output_dir':str(OUT),'pdf':str(pdf_path),'pdfs':len(pdf_by_hash),'audits':len(audit_rows),'findings':len(finding_rows)},indent=2))
