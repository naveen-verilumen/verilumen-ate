"""M7 - socket-array geometry helpers (no dependency on the rest of the engine).

The advisor places site k (0-based) at column k % cols, row k // cols of the handler
array (loadboard_advisor.socket_xy).  These helpers use the same convention so the
planner can group sites that sit close together on the board.
"""
import math

DEFAULT_COLS, DEFAULT_ROWS = 4, 2          # 05_Board_Inputs > Board > Socket_Cols / Socket_Rows


def board_geometry(board_xlsx):
    """Read Socket_Cols / Socket_Rows from 05_Board_Inputs.xlsx (first four columns only)."""
    import pandas as pd
    b = pd.read_excel(board_xlsx, sheet_name="Board").iloc[:, :4]
    kv = dict(zip(b["Parameter"], b["Value"]))
    return dict(socket_cols=int(kv["Socket_Cols"]), socket_rows=int(kv["Socket_Rows"]))


def with_geometry(cfg, board_xlsx):
    """Return a copy of cfg that carries the socket-array shape (keys socket_cols, socket_rows)."""
    out = dict(cfg)
    out.update(board_geometry(board_xlsx))
    return out


def site_grid(i, cols):
    """(column, row) of 0-based site index i."""
    return i % cols, i // cols


def cluster_order(n, group_size, cols=DEFAULT_COLS, rows=DEFAULT_ROWS):
    """Order the n sites so that every run of `group_size` consecutive sites is a compact block.

    A card that serves `group_size` sites should serve neighbours, not a whole row.
    Sites are sorted by (column block, row, column) with a block width of ceil(sqrt(group_size)),
    which gives 2x2 blocks for 4 sites on a 4x2 array: {S1,S2,S5,S6} and {S3,S4,S7,S8}.
    """
    cols = max(1, int(cols))
    w = max(1, math.ceil(math.sqrt(max(1, group_size))))

    def key(i):
        c, r = site_grid(i, cols)
        return (c // w, r, c)
    return sorted(range(n), key=key)
