"""Compatibility imports and mutable bindings for optimizer strategies."""

from __future__ import annotations

import random as random
import time as time
from dataclasses import dataclass as dataclass
from typing import Any as Any, Dict as Dict, List as List, Optional as Optional, Tuple as Tuple

import numpy as np  # noqa: F401
import pandas as pd  # noqa: F401

from .opt_config import COMPARATOR_VERSION as COMPARATOR_VERSION, OptConfig as OptConfig
from .opt_engine import ConditionalProbEngine as ConditionalProbEngine, Ticket as Ticket

from .economics import (
    baseline_distribution as baseline_distribution,
    build_value_pools_from_grid as build_value_pools_from_grid,
    compute_portfolio_economics as compute_portfolio_economics,
    evaluation_truth as evaluation_truth,
    random_ticket_baseline as random_ticket_baseline,
    realized_hits as realized_hits,
    sample_random_ticket as sample_random_ticket,
)
from .strategies._shared import (
    StrategyResult as StrategyResult,
    _fmt_hms as _fmt_hms,
    _p as _p,
    _progress_report as _progress_report,
    _true_ticket_from_step as _true_ticket_from_step,
    eval_summary as eval_summary,
    list_to_str as list_to_str,
    ticket_to_str as ticket_to_str,
    tickets_to_str as tickets_to_str,
)
from .strategies.bandit import run_bandit as run_bandit
from .strategies.evo import (
    _EVO_GENES as _EVO_GENES,
    _eval_params_over_eval as _eval_params_over_eval,
    _evo_bounds as _evo_bounds,
    _evo_clamp as _evo_clamp,
    _evo_key as _evo_key,
    run_evolutionary as run_evolutionary,
)
from .strategies.greedy import run_greedy as run_greedy, select_portfolio_greedy as select_portfolio_greedy
from .strategies.milp import run_milp as run_milp, select_milp_sum_q as select_milp_sum_q

# Keep optional backend state here so the established facade patch points remain live.
try:
    import pulp  # type: ignore

    HAS_PULP = True
except Exception:
    pulp = None  # type: ignore
    HAS_PULP = False
