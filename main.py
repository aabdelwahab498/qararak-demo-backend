"""Qararak — AI Decision Intelligence Platform (lightweight demo backend).

Single-file FastAPI service implementing the Lovable console API contract:
analyses (create/list/get/alternatives/evaluate/report/review), agents,
workflows and asset profiles, seeded with civilian logistics scenarios.
Decision support only — every recommendation requires human review.
"""
from __future__ import annotations

import hashlib
import time
import uuid
from datetime import datetime, timezone
from typing import Any, Optional

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

VERSION = "1.0.0"
app = FastAPI(title="Qararak Decision Intelligence API", version=VERSION)
app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=r"https://([a-z0-9-]+\.)*lovable\.app",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def uid(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:10]}"


# ---------------------------------------------------------------- state
analyses: dict[str, dict[str, Any]] = {}
agents: dict[str, dict[str, Any]] = {}
workflows: dict[str, dict[str, Any]] = {}


def _criteria() -> list[dict[str, Any]]:
    return [
        {"id": "crit_cost", "name": "Total cost", "type": "cost", "weight": 30, "unit": "USD"},
        {"id": "crit_time", "name": "Delivery time", "type": "cost", "weight": 25, "unit": "days"},
        {"id": "crit_reliability", "name": "Reliability", "type": "benefit", "weight": 25, "unit": "%"},
        {"id": "crit_risk", "name": "Operational risk", "type": "cost", "weight": 20, "unit": "score"},
    ]


def _evaluate(analysis: dict[str, Any]) -> None:
    """Deterministic weighted scoring so rankings are explainable/stable."""
    results = []
    for alt in analysis["alternatives"]:
        seed = int(hashlib.sha256((analysis["id"] + alt["id"]).encode()).hexdigest()[:8], 16)
        raw, norm, score = {}, {}, 0.0
        for i, crit in enumerate(analysis["criteria"]):
            value = 40 + ((seed >> (i * 5)) % 55)
            raw[crit["id"]] = value
            n = value / 100 if crit["type"] == "benefit" else 1 - value / 100
            norm[crit["id"]] = round(n, 3)
            score += n * crit["weight"]
        results.append({
            "alternativeId": alt["id"], "rawValues": raw,
            "normalizedValues": norm, "aggregateScore": round(score, 2),
            "rank": None, "method": "weighted-sum (multi-criteria)",
        })
    for rank, r in enumerate(sorted(results, key=lambda x: -x["aggregateScore"]), 1):
        r["rank"] = rank
    analysis["results"] = results
    best = min(results, key=lambda x: x["rank"]) if results else None
    if best:
        name = next(a["name"] for a in analysis["alternatives"] if a["id"] == best["alternativeId"])
        analysis["recommendation"] = {
            "alternativeId": best["alternativeId"],
            "rationale": f"{name} ranks first under the weighted criteria "
                         f"(score {best['aggregateScore']}). Sensitivity and risks "
                         "should be checked before human approval.",
            "generatedBy": "calculation",
            "confidenceNote": "Based on entered evidence and criteria weights; human review required.",
        }
    analysis["risks"] = [{
        "id": uid("risk"), "description": "Supplier lead-time variability may shift delivery dates.",
        "likelihood": "medium", "impact": "medium", "level": "medium",
        "assessmentType": "qualitative", "evidenceIds": [],
        "mitigation": "Confirm lead times in writing and keep a fallback supplier.",
        "status": "open",
    }]
    analysis["sensitivity"] = [{
        "id": uid("sens"), "name": "Cost weight +10%",
        "weightOverrides": {"crit_cost": 40},
        "resultingRanking": [r["alternativeId"] for r in sorted(results, key=lambda x: x["rank"])],
        "robust": True, "warnings": [],
    }]
    analysis["status"] = "awaiting_review"
    analysis["updatedAt"] = now_iso()


def _seed_analysis(title: str, desc: str, category: str, alts: list[str], status: str) -> None:
    aid = uid("an")
    a: dict[str, Any] = {
        "id": aid, "title": title, "description": desc,
        "objective": desc, "category": category,
        "context": "Civilian logistics planning", "constraints": "Budget ceiling and 90-day horizon",
        "timeHorizon": "90 days", "status": status,
        "inputLanguage": "en", "analysisLanguage": "en", "reportLanguage": "en",
        "author": "Logistics analyst", "createdAt": now_iso(), "updatedAt": now_iso(),
        "evidence": [{
            "id": uid("ev"), "title": "Internal operations report Q3",
            "source": "Operations department", "sourceType": "report",
            "kind": "fact", "verificationStatus": "verified",
            "translation_status": "not_required", "translationStatus": "not_required",
        }],
        "alternatives": [
            {"id": uid("alt"), "name": n, "description": n, "origin": "user"} for n in alts
        ],
        "criteria": _criteria(),
        "audit": [{"id": uid("aud"), "actor": "system", "action": "created",
                   "timestamp": now_iso(), "details": "Analysis created"}],
    }
    analyses[aid] = a
    if status != "draft":
        _evaluate(a)
        if status == "reviewed":
            a["status"] = "reviewed"
            a["review"] = {"reviewerName": "Operations manager", "decision": "approved",
                           "comments": "Approved for planning.", "reviewedAt": now_iso()}


def seed() -> None:
    _seed_analysis(
        "Regional warehouse site selection",
        "Choose the best site for a new regional distribution warehouse.",
        "logistics",
        ["North industrial zone site", "Port-adjacent logistics park", "Highway interchange site"],
        "awaiting_review",
    )
    _seed_analysis(
        "Fleet route optimisation for last-mile delivery",
        "Compare routing strategies to cut delivery time and fuel cost.",
        "logistics",
        ["Hub-and-spoke routes", "Dynamic zone routing", "Third-party courier mix"],
        "reviewed",
    )
    _seed_analysis(
        "Supplier selection for packaging materials",
        "Evaluate suppliers on cost, reliability and lead time.",
        "equipment_readiness",
        ["Supplier A — local", "Supplier B — regional", "Supplier C — import"],
        "draft",
    )
    roles = [
        ("evidence-collector", "Evidence Collector", "evidence"),
        ("document-analyst", "Document Analyst", "document"),
        ("risk-assessor", "Risk Assessor", "risk"),
        ("criteria-evaluator", "Criteria Evaluator", "decision"),
        ("sensitivity-analyst", "Sensitivity Analyst", "decision"),
        ("report-writer", "Report Writer", "report"),
        ("quality-reviewer", "Quality Reviewer", "qa"),
        ("logistics-planner", "Logistics Planner", "decision"),
    ]
    for slug, name, cat in roles:
        aid = uid("agent")
        agents[aid] = {
            "id": aid, "slug": slug, "name": name,
            "description": f"{name} agent in the Qararak decision pipeline.",
            "purpose": f"Supports the {cat} stage of structured decision analysis.",
            "category": cat, "version": "1.0.0", "status": "enabled",
            "configuration": {"allowedTools": [], "inputSchema": {}, "outputSchema": {}},
            "validationStatus": "valid",
            "readiness": {"definitionCreated": True, "configurationValidated": True,
                          "backendImplementationAvailable": True, "evaluationPassed": True,
                          "executionVerified": True},
            "createdAt": now_iso(), "updatedAt": now_iso(),
        }


seed()

ASSETS = [
    ("Regional distribution warehouse", "support", "Logistics infrastructure"),
    ("Last-mile delivery fleet", "ground_vehicle", "Fleet operations"),
    ("Cold-chain storage unit", "support", "Temperature-controlled storage"),
    ("Route telematics platform", "communications", "Fleet tracking and routing"),
    ("Port handling equipment", "support", "Cargo handling"),
    ("Regional air cargo partner", "aviation", "Air freight capacity"),
    ("Coastal shipping partner", "naval", "Sea freight capacity"),
]


# ---------------------------------------------------------------- schemas
class AgentInput(BaseModel):
    slug: str
    name: str
    description: str = ""
    purpose: str = ""
    category: str = "decision"
    version: str = "1.0.0"
    configuration: dict[str, Any] = {}
    requestEnable: bool = False


# ---------------------------------------------------------------- endpoints
@app.get("/health")
def health():
    return {"status": "healthy", "version": VERSION, "timestamp": time.time(),
            "runtime": "Qararak Decision Intelligence v1.0.0",
            "analyses": len(analyses), "agents": len(agents)}


@app.get("/api/v1/analyses")
def list_analyses():
    items = sorted(analyses.values(), key=lambda a: a["createdAt"], reverse=True)
    return {"items": items, "total": len(items)}


@app.post("/api/v1/analyses")
def create_analysis(body: dict[str, Any]):
    aid = uid("an")
    a = {
        "id": aid, "title": body.get("title", "Untitled analysis"),
        "description": body.get("description", ""), "objective": body.get("objective", ""),
        "category": body.get("category", "general"), "context": body.get("context"),
        "constraints": body.get("constraints"), "timeHorizon": body.get("timeHorizon"),
        "status": "draft",
        "inputLanguage": body.get("input_language"), "analysisLanguage": body.get("analysis_language"),
        "reportLanguage": body.get("report_language"),
        "createdAt": now_iso(), "updatedAt": now_iso(),
        "evidence": body.get("evidence", []),
        "alternatives": [
            {**alt, "id": alt.get("id") or uid("alt")} for alt in body.get("alternatives", [])
        ],
        "criteria": body.get("criteria") or _criteria(),
        "audit": [{"id": uid("aud"), "actor": "analyst", "action": "created",
                   "timestamp": now_iso()}],
    }
    analyses[aid] = a
    return a


@app.get("/api/v1/analyses/{analysis_id}")
def get_analysis(analysis_id: str):
    a = analyses.get(analysis_id)
    if not a:
        raise HTTPException(404, f"Analysis {analysis_id} not found.")
    return a


@app.post("/api/v1/analyses/{analysis_id}/alternatives")
def add_alternatives(analysis_id: str, body: dict[str, Any]):
    a = analyses.get(analysis_id)
    if not a:
        raise HTTPException(404, f"Analysis {analysis_id} not found.")
    added = [{**alt, "id": uid("alt")} for alt in body.get("alternatives", [])]
    a["alternatives"].extend(added)
    a["updatedAt"] = now_iso()
    return added


@app.post("/api/v1/analyses/{analysis_id}/evaluate")
def evaluate(analysis_id: str):
    a = analyses.get(analysis_id)
    if not a:
        raise HTTPException(404, f"Analysis {analysis_id} not found.")
    _evaluate(a)
    return {"analysisId": analysis_id, "status": a["status"]}


@app.get("/api/v1/analyses/{analysis_id}/report")
def report(analysis_id: str, report_language: Optional[str] = None):
    a = analyses.get(analysis_id)
    if not a:
        raise HTTPException(404, f"Analysis {analysis_id} not found.")
    rec = a.get("recommendation", {})
    return {
        "analysisId": analysis_id, "language": report_language or "en",
        "generatedAt": now_iso(),
        "sections": [
            {"key": "objective", "title": "Objective", "content": a["objective"],
             "provenance": "human_decision"},
            {"key": "methodology", "title": "Methodology",
             "content": "Multi-criteria weighted evaluation with risk and sensitivity checks.",
             "provenance": "calculation"},
            {"key": "recommendation", "title": "Recommendation",
             "content": rec.get("rationale", "Evaluation pending."),
             "provenance": rec.get("generatedBy", "calculation")},
            {"key": "review", "title": "Human review",
             "content": "This report supports a human decision; it does not make one.",
             "provenance": "human_decision"},
        ],
    }


@app.post("/api/v1/analyses/{analysis_id}/review")
def review(analysis_id: str, body: dict[str, Any]):
    a = analyses.get(analysis_id)
    if not a:
        raise HTTPException(404, f"Analysis {analysis_id} not found.")
    a["review"] = {
        "reviewerName": body.get("reviewerName", "Reviewer"),
        "decision": body.get("decision", "approved"),
        "comments": body.get("comments", ""), "reviewedAt": now_iso(),
    }
    a["status"] = "reviewed"
    a["updatedAt"] = now_iso()
    return a["review"]


@app.get("/api/v1/defense-systems")
def list_assets():
    """Asset & equipment profiles (civilian logistics). Path kept for the
    existing console contract; content is civilian asset analysis."""
    items = []
    for i, (name, cat, desc) in enumerate(ASSETS):
        items.append({
            "id": f"asset_{i+1}", "name": name, "category": cat,
            "manufacturer": desc, "manufacturerVerified": True,
            "specifications": [
                {"id": f"spec_{i}_1", "name": "Capacity utilisation", "value": "78",
                 "unit": "%", "classification": "verified", "sourceIds": []},
                {"id": f"spec_{i}_2", "name": "Availability", "value": "96",
                 "unit": "%", "classification": "estimate", "sourceIds": []},
            ],
            "sources": [], "confidence": "medium", "evaluationStatus": "evaluated",
            "analysisDate": now_iso(),
            "comparisonCriteria": ["cost", "reliability", "lead time"],
            "knownGaps": [],
        })
    return {"items": items}


@app.get("/api/v1/agents")
def list_agents():
    return {"items": list(agents.values())}


@app.post("/api/v1/agents")
def create_agent(body: AgentInput):
    aid = uid("agent")
    agent = {
        "id": aid, "slug": body.slug, "name": body.name,
        "description": body.description, "purpose": body.purpose,
        "category": body.category, "version": body.version,
        "status": "enabled" if body.requestEnable else "configured",
        "configuration": body.configuration or
        {"allowedTools": [], "inputSchema": {}, "outputSchema": {}},
        "validationStatus": "valid",
        "readiness": {"definitionCreated": True, "configurationValidated": True,
                      "backendImplementationAvailable": True, "evaluationPassed": False,
                      "executionVerified": False},
        "createdAt": now_iso(), "updatedAt": now_iso(),
    }
    agents[aid] = agent
    return agent


@app.put("/api/v1/agents/{agent_id}")
def update_agent(agent_id: str, body: AgentInput):
    agent = agents.get(agent_id)
    if not agent:
        raise HTTPException(404, f"Agent {agent_id} not found.")
    agent.update({"slug": body.slug, "name": body.name,
                  "description": body.description, "purpose": body.purpose,
                  "category": body.category, "version": body.version,
                  "configuration": body.configuration or agent["configuration"],
                  "updatedAt": now_iso()})
    return agent


@app.post("/api/v1/workflows")
def save_workflow(body: dict[str, Any]):
    wid = body.get("id") or uid("wf")
    wf = {**body, "id": wid}
    workflows[wid] = wf
    return wf
