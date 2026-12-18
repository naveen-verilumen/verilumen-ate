# Assumptions register

Every value below is assumed, synthetic or awaiting a decision. Nothing here is a V93000 manufacturer specification. Category: B = engineering assumption, C = synthetic or fictional sample, - = decision, not data. Fill 'Confirmed by' and 'Date' as owners answer (use the Excel copy to circulate).

| ID | Item | Current value | Category | Used for | What changes if it is wrong | Owner to confirm | Ref | Confirmed by | Date |
|---|---|---|---|---|---|---|---|---|---|
| AS-001 | DIG200: Channels_per_Card | 128 | B | Cards and slots needed | Number of cards, slots used and therefore the maximum site count | Test engineering (real V93000 specification) | D3 |  |  |
| AS-002 | DIG200: Max_Rate_Mbps | 200 | B | Card choice per pin | Which cards may carry fast pins (8000 Mbps SerDes only fits HSIO16) | Test engineering (real V93000 specification) | D3 |  |  |
| AS-003 | DIG200: Max_IO_V | 3.6 | B | Card choice per pin | Which cards may drive a pin's voltage | Test engineering (real V93000 specification) | D3 |  |  |
| AS-004 | DIG1G6: Channels_per_Card | 64 | B | Cards and slots needed | Number of cards, slots used and therefore the maximum site count | Test engineering (real V93000 specification) | D3 |  |  |
| AS-005 | DIG1G6: Max_Rate_Mbps | 1600 | B | Card choice per pin | Which cards may carry fast pins (8000 Mbps SerDes only fits HSIO16) | Test engineering (real V93000 specification) | D3 |  |  |
| AS-006 | DIG1G6: Max_IO_V | 3.6 | B | Card choice per pin | Which cards may drive a pin's voltage | Test engineering (real V93000 specification) | D3 |  |  |
| AS-007 | HSIO16: Channels_per_Card | 32 | B | Cards and slots needed | Number of cards, slots used and therefore the maximum site count | Test engineering (real V93000 specification) | D3 |  |  |
| AS-008 | HSIO16: Max_Rate_Mbps | 16000 | B | Card choice per pin | Which cards may carry fast pins (8000 Mbps SerDes only fits HSIO16) | Test engineering (real V93000 specification) | D3 |  |  |
| AS-009 | HSIO16: Max_IO_V | 1.2 | B | Card choice per pin | Which cards may drive a pin's voltage | Test engineering (real V93000 specification) | D3 |  |  |
| AS-010 | AWG8: Channels_per_Card | 8 | B | Cards and slots needed | Number of cards, slots used and therefore the maximum site count | Test engineering (real V93000 specification) | D3 |  |  |
| AS-011 | DGT16: Channels_per_Card | 16 | B | Cards and slots needed | Number of cards, slots used and therefore the maximum site count | Test engineering (real V93000 specification) | D3 |  |  |
| AS-012 | DPS_HC: Channels_per_Card | 4 | B | Cards and slots needed | Number of cards, slots used and therefore the maximum site count | Test engineering (real V93000 specification) | D3 |  |  |
| AS-013 | DPS_HC: Ch_Max_Current_A | 2 | B | Power gang size | Gang size and headroom of every rail, power cards needed | Test engineering (real V93000 specification) | D3 |  |  |
| AS-014 | DPS_HC: Ch_Max_Voltage_V | 6 | B | Power card choice | Which power card may supply a rail | Test engineering (real V93000 specification) | D3 |  |  |
| AS-015 | DPS_LC: Channels_per_Card | 32 | B | Cards and slots needed | Number of cards, slots used and therefore the maximum site count | Test engineering (real V93000 specification) | D3 |  |  |
| AS-016 | DPS_LC: Ch_Max_Current_A | 0.25 | B | Power gang size | Gang size and headroom of every rail, power cards needed | Test engineering (real V93000 specification) | D3 |  |  |
| AS-017 | DPS_LC: Ch_Max_Voltage_V | 6 | B | Power card choice | Which power card may supply a rail | Test engineering (real V93000 specification) | D3 |  |  |
| AS-018 | Utility_Lines_Total | 32 | B | Utility line check | Maximum sites if utility pins are limiting | Test engineering (real V93000 specification) | D4 |  |  |
| AS-019 | HC_Threshold_A | 1 | B | Power card choice | Which rails try the high-current card first | Test engineering (real V93000 specification) | D4 |  |  |
| AS-020 | Tester_Class | V93000, class not specified | B | Labelling only | Nothing computed; wording in reports | Test engineering (real V93000 specification) | D4 |  |  |
| AS-021 | Installed inventory: DIG200 | 2 | C | Installed scenario | Installed maximum sites and the purchase gap list | Test engineering (real installed tester) | D8 |  |  |
| AS-022 | Installed inventory: DIG1G6 | 5 | C | Installed scenario | Installed maximum sites and the purchase gap list | Test engineering (real installed tester) | D8 |  |  |
| AS-023 | Installed inventory: HSIO16 | 1 | C | Installed scenario | Installed maximum sites and the purchase gap list | Test engineering (real installed tester) | D8 |  |  |
| AS-024 | Installed inventory: DGT16 | 1 | C | Installed scenario | Installed maximum sites and the purchase gap list | Test engineering (real installed tester) | D8 |  |  |
| AS-025 | Installed inventory: AWG8 | 1 | C | Installed scenario | Installed maximum sites and the purchase gap list | Test engineering (real installed tester) | D8 |  |  |
| AS-026 | Installed inventory: DPS_HC | 4 | C | Installed scenario | Installed maximum sites and the purchase gap list | Test engineering (real installed tester) | D8 |  |  |
| AS-027 | Installed inventory: DPS_LC | 2 | C | Installed scenario | Installed maximum sites and the purchase gap list | Test engineering (real installed tester) | D8 |  |  |
| AS-028 | Board: Pogo_Ring_Radius | 210 | C | Advisor estimates | Advisor route lengths, loss and PDN estimates | Board design team | - |  |  |
| AS-029 | Board: Slots_On_Ring | 32 | C | Advisor estimates | Advisor route lengths, loss and PDN estimates | Board design team | - |  |  |
| AS-030 | Board: Socket_Cols | 4 | C | Socket limit, advisor geometry and rules | Socket array limit and recommended sites | Test engineering | D9 |  |  |
| AS-031 | Board: Socket_Rows | 2 | C | Socket limit, advisor geometry and rules | Socket array limit and recommended sites | Test engineering | D9 |  |  |
| AS-032 | Board: Socket_Pitch_X | 60 | C | Advisor estimates | Advisor route lengths, loss and PDN estimates | Board design team | - |  |  |
| AS-033 | Board: Socket_Pitch_Y | 80 | C | Advisor estimates | Advisor route lengths, loss and PDN estimates | Board design team | - |  |  |
| AS-034 | Board: Route_Detour_Factor | 1.25 | C | Advisor estimates | Advisor route lengths, loss and PDN estimates | Board design team | - |  |  |
| AS-035 | Board: Escape_Length | 10 | C | Advisor estimates | Advisor route lengths, loss and PDN estimates | Board design team | - |  |  |
| AS-036 | Board: Fixed_Loss_HS | 1.5 | C | Advisor estimates | Advisor route lengths, loss and PDN estimates | Board design team | - |  |  |
| AS-037 | Board: SerDes_Loss_Budget | 8 | C | Advisor estimates | Advisor route lengths, loss and PDN estimates | Board design team | - |  |  |
| AS-038 | Board: DDR_Max_Length | 200 | C | Advisor estimates | Advisor route lengths, loss and PDN estimates | Board design team | - |  |  |
| AS-039 | Board: DDR_Site_Skew_Max | 50 | C | Advisor estimates | Advisor route lengths, loss and PDN estimates | Board design team | - |  |  |
| AS-040 | Board: PDN_Ripple_Pct | 0.03 | C | Advisor estimates | Advisor route lengths, loss and PDN estimates | Board design team | - |  |  |
| AS-041 | Board: PDN_Step_Fraction | 0.5 | C | Advisor estimates | Advisor route lengths, loss and PDN estimates | Board design team | - |  |  |
| AS-042 | Board: Gang_Headroom_Min | 0.2 | C | Advisor estimates | Advisor route lengths, loss and PDN estimates | Board design team | - |  |  |
| AS-043 | Package: Package | FCBGA-210 | C | Socket and ball-current checks | Socket choice and ball-current risk | Package / device owner | - |  |  |
| AS-044 | Package: Ball_Pitch | 0.8 | C | Socket and ball-current checks | Socket choice and ball-current risk | Package / device owner | - |  |  |
| AS-045 | Package: Body_Size | 13 | C | Socket and ball-current checks | Socket choice and ball-current risk | Package / device owner | - |  |  |
| AS-046 | Package: Max_Ball_Current | 0.5 | C | Socket and ball-current checks | Socket choice and ball-current risk | Package / device owner | - |  |  |
| AS-047 | Package: Insertions_Required | 200000 | C | Socket and ball-current checks | Socket choice and ball-current risk | Package / device owner | - |  |  |
| AS-048 | Fab limit: Max_Layers | 40 | C | Layer and thickness limits | Recommended layers and feasibility of the board | Board fabrication contact | - |  |  |
| AS-049 | Fab limit: Max_Thickness | 6.35 | C | Layer and thickness limits | Recommended layers and feasibility of the board | Board fabrication contact | - |  |  |
| AS-050 | Fab limit: Layer_Thickness_Avg | 0.15 | C | Layer and thickness limits | Recommended layers and feasibility of the board | Board fabrication contact | - |  |  |
| AS-051 | Fab limit: Min_Trace | 0.075 | C | Layer and thickness limits | Recommended layers and feasibility of the board | Board fabrication contact | - |  |  |
| AS-052 | Fab limit: Max_Aspect_Ratio | 20 | C | Layer and thickness limits | Recommended layers and feasibility of the board | Board fabrication contact | - |  |  |
| AS-053 | Socket option: SKT-STD | 0.5 mm, 1.5 A, 4 GHz, 500000 insertions, 1800 USD | C | Socket recommendation | Which socket passes and its cost | Board design team | - |  |  |
| AS-054 | Socket option: SKT-SHORT | 0.4 mm, 2.0 A, 10 GHz, 250000 insertions, 2800 USD | C | Socket recommendation | Which socket passes and its cost | Board design team | - |  |  |
| AS-055 | Socket option: SKT-COAX | 0.5 mm, 1.0 A, 15 GHz, 300000 insertions, 3500 USD | C | Socket recommendation | Which socket passes and its cost | Board design team | - |  |  |
| AS-056 | Socket option: SKT-ELAST | 0.3 mm, 0.5 A, 40 GHz, 50000 insertions, 2200 USD | C | Socket recommendation | Which socket passes and its cost | Board design team | - |  |  |
| AS-057 | Laminate: FR4-STD | 0.8 dB/in at 4 GHz, cost x1.0, +0 wk | C | Laminate recommendation | Loss estimate, cost and lead time | Board design team | - |  |  |
| AS-058 | Laminate: MID-LOSS | 0.5 dB/in at 4 GHz, cost x1.35, +1 wk | C | Laminate recommendation | Loss estimate, cost and lead time | Board design team | - |  |  |
| AS-059 | Laminate: LOW-LOSS | 0.33 dB/in at 4 GHz, cost x1.9, +2 wk | C | Laminate recommendation | Loss estimate, cost and lead time | Board design team | - |  |  |
| AS-060 | Laminate: ULTRA-LOW | 0.24 dB/in at 4 GHz, cost x2.6, +3 wk | C | Laminate recommendation | Loss estimate, cost and lead time | Board design team | - |  |  |
| AS-061 | 06_Past_Boards: 40 past boards | synthetic, seed 7 | C | ML cost, lead time and SI/PI estimates | All machine-learning outputs (advisory only) | Board design team (replace with real board records) | D7 |  |  |
| AS-062 | Agent port | 8009 (placeholder) | - | run_suite, port registry, MCP | Where the agent is reached | DevOps | D2 |  |  |
| AS-063 | Test-time saving rule | optimized = baseline x baseline_sites / recommended_sites | - | TTO graph | Saved milliseconds shown in the graph | Owner of the TTO block | D5 |  |  |
| AS-064 | escape_risk_ppm | 0 | - | TTO graph | Escape risk shown (no data supports another value) | Owner of the TTO block | D6 |  |  |
