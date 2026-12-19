"""Three ways to give a range around a corrected crack total (stub: empty functions)."""

METHODS = ("t", "log-t", "rescaled-bootstrap")
DRAWS = 2000


def rescale(population, labelled):
    raise NotImplementedError


def t_range(estimate, standard_error, df, level):
    raise NotImplementedError


def log_t_range(estimate, standard_error, df, level):
    raise NotImplementedError


def bootstrap_estimates(centre, parts, draws, seed):
    raise NotImplementedError
