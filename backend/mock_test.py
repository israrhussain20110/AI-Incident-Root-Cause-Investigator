import asyncio
import json
from datetime import datetime, timezone
import httpx

async def seed_and_analyze():
    print("Testing end-to-end incident flow...")
    async with httpx.AsyncClient(base_url="http://localhost:8000/api/v1") as client:
        # 1. Create Incident
        res = await client.post("/incidents", json={
            "title": "Mock Auth DB Timeout",
            "description": "API requests are failing due to auth service timing out.",
            "severity": "P1"
        })
        incident = res.json()
        incident_id = incident["id"]
        print(f"Created Incident: {incident_id}")

        # 2. Add Logs
        now = datetime.now(timezone.utc).isoformat()
        await client.post(f"/incidents/{incident_id}/logs", json={
            "lines": [
                f"[{now}] ERROR [auth-service] Connection to database timed out after 3000ms",
                f"[{now}] ERROR [auth-service] Connection pool exhausted"
            ]
        })
        print("Added Logs")

        # 3. Add Commits
        await client.post(f"/incidents/{incident_id}/commits", json={
            "commits": [
                {
                    "sha": "a1b2c3d4e5",
                    "author": "dev@company.com",
                    "message": "fix: reduce auth db max_connections to save memory",
                    "timestamp": now,
                    "files_changed": ["auth-service/db_config.yml"]
                }
            ]
        })
        print("Added Commits")

        # 4. Add Alerts
        await client.post(f"/incidents/{incident_id}/alerts", json={
            "alerts": [
                {
                    "alert_name": "HighLatencyAlert",
                    "severity": "critical",
                    "source": "auth-service",
                    "timestamp": now,
                    "description": "P99 latency > 3s on /auth endpoint"
                }
            ]
        })
        print("Added Alerts")
        
        print(f"Wait for analysis to complete on the frontend to test WebSockets: ws://localhost:8000/api/v1/incidents/{incident_id}/stream")

if __name__ == "__main__":
    asyncio.run(seed_and_analyze())
