from dataclasses import dataclass
from enum import StrEnum

from neomodel import (
    AsyncRelationshipDefinition,
    AsyncRelationshipManager,
    AsyncStructuredRel,
    AsyncZeroOrMore,
)
from neomodel.util import RelationshipDirection

from .abtract_wrapper import NodeWrapper

DEFAULT_CARDINALITY = AsyncZeroOrMore


class RelDir(StrEnum):
    TO = "to"
    FROM = "from"
    EITHER = "either"

    def convert(self) -> RelationshipDirection:
        if self == RelDir.TO:
            return RelationshipDirection.OUTGOING
        elif self == RelDir.FROM:
            return RelationshipDirection.INCOMING
        else:
            return RelationshipDirection.EITHER


@dataclass
class RelationArgs:
    """
    `direction` (required): "to" or "from"
    `relation_type` (optional): label for relationship in the graph. If not provided, will be inferred from the attribute name.
    `cardinality` (optional): relationship manager type from `neomodel`.
    """

    direction: RelDir
    label: str | None = None
    cardinality: type[AsyncRelationshipManager] = DEFAULT_CARDINALITY


# TODO: Refactor using property parsing functions of BaseNodeModel
class TypedRelModel:
    _rel_model: type[AsyncStructuredRel] = AsyncStructuredRel

    def __init_subclass__(cls, **kwargs) -> None:
        super().__init_subclass__(**kwargs)
        pass


class TypedRel[OwnerT: NodeWrapper, OtherT: NodeWrapper, RelT: TypedRelModel]:
    """Owner is the node class on which this relationship is defined."""

    _rel: AsyncRelationshipDefinition
    _rel_manager: AsyncRelationshipManager

    def __init__(
        self,
        relation_object: AsyncRelationshipDefinition,
        relation_manager: AsyncRelationshipManager,
    ) -> None:
        self._rel = relation_object
        self._rel_manager = relation_manager
