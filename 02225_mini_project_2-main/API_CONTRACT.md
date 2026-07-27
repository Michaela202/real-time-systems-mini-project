# API Contract (Math + Simulator Teams)

## Units
- All internal logic uses **seconds** and **bytes**.
- The infrastructure layer handles µs → s conversion.

## Math Interface
Analytical functions must accept **stream objects + competing streams + port config**.
Keep function signatures stable:
- `wcrt_sp_single_link(target_stream, higher_or_equal_streams, lower_priority_max_frame_bytes, link_bandwidth_bps)`
- `wcrt_single_link(target_stream, same_priority_streams, lower_priority_max_frame_bytes, link_bandwidth_bps, class_b_shaper, class_a_shaper)`

## Simulator Interface
Simulator must return:
- `response_times_by_stream: dict[str, list[float]]`
- `deadline_miss_by_stream: dict[str, int]`

## Routing
- Infrastructure consumes **all paths** from `routes.json` and aggregates the max.
- If simulation or math changes routing assumptions, it must still use `node` + `port` ids.

## Switch Config
- All PCP → queue mapping and CBS parameters live in `switch_config.json`.
- No hardcoding in math/simulator. If you need new params, add them to the config first.
