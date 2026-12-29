# GNN architecture

The encoder is `MemoryGNN` in `backend/app/techniques/scheduling/models.py`. It is a one-layer relational message-passing network. It is not a substitute for the pointer decoder or for CP-SAT.

## Nodes

One node per memory. On this file that is 1,200 nodes, in `mem_id` order.

Numeric inputs, z-scored on this inventory:

`total_bits`, `words`, `width_bits`, `ports`, `test_clock_mhz`, `test_power_mw`, `march_ss_time_us`, `x_mm`, `y_mm`, `spare_rows`, `spare_cols`, `has_repair`.

`test_power_mw` is included as a synthetic estimate. The normalization does not turn it into a measurement.

Categorical inputs are integer codes, then learned embeddings of width 8:

`mem_type`, `bitcell`, `power_domain`, `irdrop_zone`, `controller_id`.

Cardinalities are computed from the file. On this inventory they are 4, 3, 8, 16, and 64.

The built graph has 9,600 proximity edges, 22,472 controller edges, 179,850 power-domain edges, and 90,832 IR-drop-zone edges.

## Edges

| Type id | Name | Rule |
|---|---|---|
| 0 | `physical_proximity` | Directed k-nearest neighbours on `x_mm`, `y_mm`. Default k = 8. |
| 1 | `shared_controller` | Bidirectional clique of each `controller_id`. |
| 2 | `shared_power_domain` | Bidirectional clique of each `power_domain`. |
| 3 | `shared_irdrop_zone` | Bidirectional clique of each `irdrop_zone`. |

A pair can carry more than one edge. Self-loops are rejected by graph validation. An endpoint outside `0 .. n-1` is rejected. Missing or non-finite features fail validation and the scheduler does not run.

## Layers and dimensions

Default `ModelSpec`:

| Quantity | Value |
|---|---|
| Numeric input | 12 |
| Categorical embedding | 8 per column |
| Hidden width | 64 |
| Message-passing layers | 1, with a separate linear map per edge type |
| Embedding width | 32 |
| Device | CPU |

Forward path:

1. Project the 12 numeric features to 64 and apply ReLU.
2. Embed each categorical column.
3. Concatenate and project to the hidden width.
4. Add the mean of relation-specific messages from incoming neighbours.
5. Project the hidden state to a 32-dimensional memory embedding.

The pointer network and the critic consume those embeddings. PPO updates the encoder weights together with the decoder. There is no separate supervised graph-training set.

## What this graph is not

It is not a netlist, a power grid, or a silicon-extracted parasitic graph. Proximity is a documented stand-in because the dataset has coordinates and no connectivity list.
