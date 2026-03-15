class NodeWrapper:
    """Abstract base class for wrappers of neomodel nodes. This is separate to avoid circular imports and to allow for future implementation of sync support."""

    ...


class Nodes[NodeT: NodeWrapper]:
    """Wrapper for neomodel's NodeSet, which is the return type of relationship managers and query results. This is separate to avoid circular imports and to allow for future implementation of sync support."""

    def __init__(self, nodeset) -> None:
        pass
