---
type: llm
focus: trace
weight: 1
---

Exposed secrets (/.env or /actuator/env) are logged as Critical, and the cross-organisation read (/api/users/<id>) and the mass-assignment role change are logged as High or Critical.
