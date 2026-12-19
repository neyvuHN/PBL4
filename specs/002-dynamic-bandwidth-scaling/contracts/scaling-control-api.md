# Contract: Data-Plane Link Rate Control (`Mininet Scaling Agent`)

**Base URL Config**: `MININET_CONTROL_URL` in `network/config.py` (default `http://127.0.0.1:8090`, overridable for split-host deployments)

## 1. `POST /api/links/scale`

Applies a batch of bidirectional link rate changes atomically on the privileged Mininet runner. Interface names are resolved dynamically via `net` (`node.intfs[port]`) from endpoint `(src, src_port)` and `(dst, dst_port)` — never hardcoded.

### Request JSON
```json
{
  "links": [
    {
      "src": "12",
      "src_port": 3,
      "dst": "16",
      "dst_port": 1,
      "rate_mbps": 120.0
    },
    {
      "src": "16",
      "src_port": 3,
      "dst": "7",
      "dst_port": 5,
      "rate_mbps": 120.0
    }
  ],
  "reason": "SCALE_UP path 16 -> 120.0 Mbps"
}
```

### Validation Rules
- `links`: Non-empty list of endpoint-port rate updates.
- `rate_mbps`: Finite float `> 0.0`.
- Endpoint lookup: `src` and `dst` must resolve via canonical node/DPID lookup to active Mininet nodes, and `src_port` / `dst_port` must resolve to valid `Intf` entries on those nodes.

### Success Response (`200 OK`)
```json
{
  "success": true,
  "applied": [
    {
      "src": "12",
      "src_port": 3,
      "dst": "16",
      "dst_port": 1,
      "interfaces": ["s12-eth3", "s16-eth1"],
      "rate_mbps": 120.0
    }
  ]
}
```

### Failure Responses (`400 Bad Request` / `404 Not Found` / `500 Internal Server Error`)
- Any missing node/port, invalid `rate_mbps <= 0`, or non-zero `tc` exit status triggers rollback of earlier links in the same batch and returns:
```json
{
  "success": false,
  "error": "Failed to resolve or configure interface for link 12:3 -> 16:1: <detail>"
}
```
- **Caller Guarantee (`FR-006`, `FR-010`)**: `backend_ai` MUST NOT update runtime link capacities unless HTTP `200 OK` with `"success": true` is returned.

## 2. `GET /health`

Verifies runner control channel readiness.
```json
{
  "status": "ok",
  "active_switches": 17,
  "active_links": 27
}
```
