# RightSize

RightSize picks, for each AI request, the model and reasoning effort with the smallest environmental footprint that still meets the required quality and speed, and routes live requests to it.

## Language

### Routing

**Proxy**:
RightSize's OpenAI-compatible server that receives a client's request, decides which model should answer it, and forwards it to the Upstream.
_Avoid_: gateway, router, RightSize server

**Router**:
The prompt classifier that detects a request's task, difficulty and answer length. It is one part of the Proxy, not the Proxy itself.
_Avoid_: classifier, gateway

**Upstream**:
The OpenAI-compatible endpoint the Proxy forwards requests to (by default Vercel AI Gateway).
_Avoid_: gateway, provider, backend

**Decision**:
The Proxy's choice for one request: the model picked, why, and the footprint and cost it is expected to save.
_Avoid_: route, routing result

**Quality floor**:
The minimum share of the best usable model's quality score that a model must reach to be chosen for a request.
_Avoid_: threshold, quality bar

**Objective**:
The rule used to pick among the models that pass the quality floor: lowest carbon, lowest dollar cost, or a balance of the two.
_Avoid_: strategy, mode

### Deployment

**Deployment**:
One running Proxy together with its settings. It is either Self-hosted or on RightSize Cloud.
_Avoid_: instance, install

**Self-hosted**:
A Deployment that a single developer runs on their own machine, using their own Upstream key.
_Avoid_: local mode, on-prem

**RightSize Cloud**:
The hosted offering, in which RightSize runs the Proxy for its customers from the same open-source codebase.
_Avoid_: SaaS, hosted version, managed proxy

**Organization**:
A RightSize Cloud customer. It owns the Upstream key and its Projects.
_Avoid_: account, tenant, team, workspace

**Project**:
One app or agent inside an Organization, with its own routing settings, budget and usage.
_Avoid_: app, environment, workspace

**Console**:
The RightSize Cloud web interface where an Organization manages its Projects, keys and usage.
_Avoid_: dashboard, admin, the app (the Streamlit app is a separate analysis tool)

**Upstream key**:
The credential the Proxy uses to call the Upstream. On RightSize Cloud an Organization brings its own, or uses the House key until its Trial credit runs out.
_Avoid_: API key, provider key

**House key**:
RightSize's own Upstream key, lent to Organizations that have not brought their own.
_Avoid_: shared key, default key

**Trial credit**:
The small dollar amount an Organization may spend through the House key. It is separate from any Project budget, and whichever runs out first stops forwarding.
_Avoid_: free tier, credits, allowance

**Access token**:
The credential a client presents to the Proxy to be allowed to use it. On RightSize Cloud each one belongs to exactly one Project.
_Avoid_: API key, proxy key
