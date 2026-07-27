import json
import copy
from pathlib import Path

# ============================================================
# TSN CBS PAPER FIGURE GENERATOR
#
# Generates complete test-case suites for:
#   - Figure 6
#   - Figure 7
#   - Figure 8
#
# Output:
#
# generated_cases/
# ├── figure6/
# ├── figure7/
# └── figure8/
#
# Each subdirectory contains multiple experiments.
#
# ============================================================

OUTPUT_ROOT = Path("generated_cases")

# ============================================================
# Common topology
# ============================================================

TOPOLOGY = {
    "topology": {
        "delay_units": "MICRO_SECOND",
        "default_bandwidth_mbps": 100,

        "switches": [
            {
                "id": "SW0",
                "ports": 8,
                "domain": 0
            },
            {
                "id": "SW1",
                "ports": 8,
                "domain": 0
            }
        ],

        "end_systems": [
            {
                "id": "ES0",
                "domain": 0
            },
            {
                "id": "ES1",
                "domain": 0
            }
        ],

        "links": [
            {
                "id": "Link0",
                "source": "SW0",
                "destination": "SW1",
                "sourcePort": 2,
                "destinationPort": 2,
                "domain": 0,
                "bandwidth_mbps": 100,
                "delay": 25.0
            },
            {
                "id": "Link1",
                "source": "SW1",
                "destination": "SW0",
                "sourcePort": 2,
                "destinationPort": 2,
                "domain": 0,
                "bandwidth_mbps": 100,
                "delay": 25.0
            },
            {
                "id": "Link2",
                "source": "SW0",
                "destination": "ES1",
                "sourcePort": 6,
                "destinationPort": 0,
                "domain": 0,
                "bandwidth_mbps": 100,
                "delay": 5.0
            },
            {
                "id": "Link3",
                "source": "ES1",
                "destination": "SW0",
                "sourcePort": 0,
                "destinationPort": 6,
                "domain": 0,
                "bandwidth_mbps": 100,
                "delay": 5.0
            },
            {
                "id": "Link4",
                "source": "SW1",
                "destination": "ES0",
                "sourcePort": 6,
                "destinationPort": 0,
                "domain": 0,
                "bandwidth_mbps": 100,
                "delay": 5.0
            },
            {
                "id": "Link5",
                "source": "ES0",
                "destination": "SW1",
                "sourcePort": 0,
                "destinationPort": 6,
                "domain": 0,
                "bandwidth_mbps": 100,
                "delay": 5.0
            }
        ]
    }
}

# ============================================================
# Parameters inspired by paper
# ============================================================

H_SIZE = 100
M_SIZE = 300
BE_SIZE = 1500

BASE_H_PERIOD = 5000

M_PERIOD = 30000
BE_PERIOD = 100000

# ============================================================
# Utilities
# ============================================================

def save_json(path, data):
    with open(path, "w") as f:
        json.dump(data, f, indent=2)

def make_route(flow_id):
    return {
        "flow_id": flow_id,
        "paths": [
            [
                {
                    "node": "ES0",
                    "port": 0
                },
                {
                    "node": "SW1",
                    "port": 2
                },
                {
                    "node": "SW0",
                    "port": 6
                },
                {
                    "node": "ES1",
                    "port": 0
                }
            ]
        ],
        "min_e2e_delay": 15000.0
    }

# ============================================================
# Stream generators
# ============================================================

def make_h_stream(idx, period):
    return {
        "id": idx,
        "name": f"H{idx}",
        "source": "ES0",
        "destinations": [
            {
                "id": "ES1",
                "deadline": period
            }
        ],
        "type": "ISOCHRONOUS",
        "PCP": 2,
        "size": H_SIZE,
        "period": period,
        "redundancy": 0
    }

def make_m_stream(idx, period=M_PERIOD):
    return {
        "id": idx,
        "name": f"M{idx}",
        "source": "ES0",
        "destinations": [
            {
                "id": "ES1",
                "deadline": period
            }
        ],
        "type": "ISOCHRONOUS",
        "PCP": 1,
        "size": M_SIZE,
        "period": period,
        "redundancy": 0
    }

def make_be_stream(idx):
    return {
        "id": idx,
        "name": "BE",
        "source": "ES0",
        "destinations": [
            {
                "id": "ES1",
                "deadline": BE_PERIOD
            }
        ],
        "type": "ISOCHRONOUS",
        "PCP": 0,
        "size": BE_SIZE,
        "period": BE_PERIOD,
        "redundancy": 0
    }

# ============================================================
# Case writer
# ============================================================

def write_case(case_dir, streams):

    case_dir.mkdir(parents=True, exist_ok=True)

    routes = [make_route(i) for i in range(len(streams))]

    streams_json = {
        "delay_units": "MICRO_SECOND",
        "streams": streams
    }

    routes_json = {
        "delay_units": "MICRO_SECOND",
        "routes": routes
    }

    save_json(case_dir / "streams.json", streams_json)
    save_json(case_dir / "routes.json", routes_json)
    save_json(case_dir / "topology.json", TOPOLOGY)

# ============================================================
# FIGURE 6
#
# Vary high-priority stream count
# Constant total H utilization
# ============================================================

def generate_figure6():

    fig_dir = OUTPUT_ROOT / "figure6"

    NH_VALUES = list(range(1, 21))

    for nh in NH_VALUES:

        period_h = BASE_H_PERIOD * nh

        streams = []

        sid = 0

        # H streams
        for _ in range(nh):
            streams.append(make_h_stream(sid, period_h))
            sid += 1

        # One M stream
        streams.append(make_m_stream(sid))
        sid += 1

        # One BE stream
        streams.append(make_be_stream(sid))

        write_case(
            fig_dir / f"nh_{nh}",
            streams
        )

        print(f"[FIG6] Generated nh={nh}")

# ============================================================
# FIGURE 7
#
# One H stream
# Vary medium-priority streams
# ============================================================

def generate_figure7():

    fig_dir = OUTPUT_ROOT / "figure7"

    NM_VALUES = [1, 2, 5, 10, 20, 30, 40, 50]

    for nm in NM_VALUES:

        streams = []

        sid = 0

        # One H stream
        streams.append(make_h_stream(sid, 5000))
        sid += 1

        # M streams
        period_m = 5000 * nm

        for _ in range(nm):
            streams.append(make_m_stream(sid, period_m))
            sid += 1

        # One BE stream
        streams.append(make_be_stream(sid))

        write_case(
            fig_dir / f"nm_{nm}",
            streams
        )

        print(f"[FIG7] Generated nm={nm}")

# ============================================================
# FIGURE 8
#
# Many H streams
# Vary M streams
# ============================================================

def generate_figure8():

    fig_dir = OUTPUT_ROOT / "figure8"

    NM_VALUES = [1, 2, 5, 10, 20, 30, 40, 50, 75, 100]

    NH = 15

    for nm in NM_VALUES:

        streams = []

        sid = 0

        # 15 H streams
        period_h = BASE_H_PERIOD * NH

        for _ in range(NH):
            streams.append(make_h_stream(sid, period_h))
            sid += 1

        # Variable M streams
        period_m = 5000 * nm

        for _ in range(nm):
            streams.append(make_m_stream(sid, period_m))
            sid += 1

        # BE stream
        streams.append(make_be_stream(sid))

        write_case(
            fig_dir / f"nm_{nm}",
            streams
        )

        print(f"[FIG8] Generated nm={nm}")

# ============================================================
# Main
# ============================================================

def main():

    OUTPUT_ROOT.mkdir(exist_ok=True)

    generate_figure6()
    generate_figure7()
    generate_figure8()

    print("\nAll figure test cases generated.")

if __name__ == "__main__":
    main()