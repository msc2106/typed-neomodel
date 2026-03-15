import datetime
import logging
import typing
from collections.abc import Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from inspect import get_annotations
from types import UnionType
from typing import Any, Self, dataclass_transform

import neomodel.properties as properties
from neomodel import AsyncRelationshipDefinition, AsyncStructuredNode
from pydantic import BaseModel

from typed_neomodel.abtract_wrapper import Nodes, NodeWrapper

from .typed_rel import (
    DEFAULT_CARDINALITY,
    RelationArgs,
    RelDir,
    TypedRel,
)

logger = logging.getLogger(__name__)


@dataclass
class PropertyType:
    property_base: type
    required: bool
    array: bool


@dataclass
class RelType:
    owner_type: type
    other_type: type
    rel_model: type


@dataclass
class _RelField:
    init: bool = field(default=False)


def RelField(init=False) -> Any:
    return _RelField(init=init)


def parse_node_annotation(annotation: type) -> PropertyType | RelType:
    """Parses the PropertyType from a type annotation. Returns `None` for TypedRel annotations."""
    origin = typing.get_origin(annotation)
    args = typing.get_args(annotation)
    required = True
    if origin is None:
        return PropertyType(property_base=annotation, required=True, array=False)
    elif origin is typing.Optional or (
        (origin is typing.Union or origin is UnionType) and type(None) in args
    ):
        non_none_args = [arg for arg in args if arg is not type(None)]
        if len(non_none_args) == 1:
            inner_annotation = non_none_args[0]
            inner_origin = typing.get_origin(inner_annotation) or inner_annotation
            if inner_annotation is list:
                required = False
                origin = inner_origin
                args = typing.get_args(inner_annotation)
                if not args:
                    raise ValueError(
                        f"Unsupported annotation: {annotation}. list[] must have a type argument."
                    )
            else:
                return PropertyType(
                    property_base=non_none_args[0], required=False, array=False
                )
        else:
            raise ValueError(
                f"Unsupported annotation: {annotation}. Only single non-None type is supported for Optional."
            )
    elif origin is TypedRel and len(args) == 3:
        return RelType(*args)
    if origin is list and len(args) == 1:
        return PropertyType(property_base=args[0], required=required, array=True)
    else:
        raise ValueError(
            f"Unsupported annotation: {annotation}. Only simple types, Optional[T], and list[T] are supported."
        )


def construct_property(
    property_type: PropertyType,
    default_value: typing.Any | None,
    property_annotation: typing.Any | None,
) -> properties.Property:
    property_kwargs = {
        "required": property_type.required and default_value is None,
        "default": default_value,
    }
    inner_property_kwargs = {}
    if property_type.property_base is str:
        property_class = properties.StringProperty
    elif property_type.property_base is int:
        property_class = properties.IntegerProperty
    elif property_type.property_base is float:
        property_class = properties.FloatProperty
    elif property_type.property_base is bool:
        property_class = properties.BooleanProperty
    elif property_type.property_base is datetime.datetime:
        property_class = properties.DateTimeProperty
    elif property_type.property_base is datetime.date:
        property_class = properties.DateProperty
    elif issubclass(property_type.property_base, StrEnum):
        property_class = properties.StringProperty
        inner_property_kwargs["choices"] = {
            e.value: e.value for e in property_type.property_base
        }
    elif issubclass(property_type.property_base, BaseModel):
        property_class = properties.JSONProperty
        inner_property_kwargs["ensure_ascii"] = False
    elif property_type.property_base == "NeomodelPoint":
        raise NotImplementedError("NeomodelPoint handling not implemented yet.")
    else:
        logger.debug("Fell through")
        raise ValueError(
            f"Unsupported property base type: {property_type.property_base}."
        )
    # Validating the annotation if present
    if property_annotation is not None:
        if not (property_type.array or isinstance(property_annotation, property_class)):
            raise TypeError(
                f"Property annotation type {type(property_annotation)} does not match expected property class {property_class}."
            )
        if property_type.array and not (
            isinstance(property_annotation, properties.ArrayProperty)
            and isinstance(property_annotation.base_property, property_class)
        ):
            raise TypeError(
                f"Property annotation type {type(property_annotation)} does not match expected ArrayProperty of base property class {property_class}."
            )
        # Check consistency of required
        # NOTE: not bothering to validate default or choices. For both of these, the model's behavior itself ensures consistency. (The only potential problem with choices is if the DB is manually modified to have an invalid value.)
        if property_annotation.required != property_type.required:
            raise ValueError(
                "Mismatch between property annotation 'required' and property type 'required'."
            )
    # Return the annotated property if provided, otherwise construct a new one
    return (
        property_annotation
        if property_annotation is not None
        else property_class(**property_kwargs, **inner_property_kwargs)
        if not property_type.array
        else properties.ArrayProperty(
            property_class(**inner_property_kwargs), **property_kwargs
        )
    )


def construct_relation_definition(
    rel_type: RelType, rel_metadata: RelationArgs | str | None, attr_name: str
) -> AsyncRelationshipDefinition:
    match rel_metadata:
        case None:
            direction = RelDir.EITHER
            label = attr_name.upper()
            cardinality = DEFAULT_CARDINALITY
        case RelationArgs(direction=direction, label=label, cardinality=cardinality):
            label = label or attr_name.upper()
        case RelDir() as direction:
            label = attr_name.upper()
            cardinality = DEFAULT_CARDINALITY
        case str(direction) if direction in RelDir.__members__:
            direction = RelDir(direction)
            label = attr_name.upper()
            cardinality = DEFAULT_CARDINALITY
        case str(label):
            direction = RelDir.EITHER
            cardinality = DEFAULT_CARDINALITY
        case _:
            raise ValueError(
                f"Invalid relationship metadata for attribute {attr_name}: {rel_metadata}"
            )
    return AsyncRelationshipDefinition(
        direction=direction.convert(),
        cls_name=rel_type.other_type.__name__,
        relation_type=label,
        model=rel_type.rel_model,
        manager=cardinality,
    )


# TODO: Define and parse Field classes for properties and relations (the latter with init set to false), containing needed data
# For some reason don't need field for protected properties


@dataclass_transform(kw_only_default=True, field_specifiers=(RelField,))
class BaseNodeModel(NodeWrapper):
    """Base class for (async) typed neomodel node models.

    ```
    class MyNodeModel(BaseNodeModel):
        uid: Annotated[str, UniqueIdProperty()]
        name: str
        score: int | None = None
        friends: Annotated[TypedRel['MyNodeModel', 'MyNodeModel', 'FriendRel'], "FRIENDS_WITH"]
        lives_in: Annotated[TypedRel['MyNodeModel', 'CityNodeModel', 'LivedInRel'], "to"]
        hometown: Annotated[TypedRel['MyNodeModel', 'CityNodeModel', 'LivedInRel'], RelationArgs("to", "HAS_HOMETOWN")]
        json_data: SomePydanticModel
    ```

    The following property type transformations can be performed automatically:
    - str -> StringProperty
    - int -> IntegerProperty
    - float -> FloatProperty
    - bool -> BooleanProperty
    - datetime.datetime -> DateTimeProperty
    - datetime.date -> DateProperty
    - AnyPydanticModel -> JSONProperty (data will be serialized/deserialized automatically)
    - StrEnum -> StringProperty with choices
    - list[T] -> ArrayProperty, where T is one of the above types

    Values defined in the class definition will be passed as default value. Other property types and other options must be explicitly Annotated. Any property name beginning with an underscore will not be included in the underlying node or auto-built constructor. The properties `_node_class` and `_node` are reserved.
    """

    _RESERVED_ATTRS = {
        "_node_class",
        "_node",
        "nodes",
        "_RESERVED_ATTRS",
        "_properties",
        "_relationships",
    }

    _node_class: type[AsyncStructuredNode]
    _node: AsyncStructuredNode
    _properties: list[str]
    _relationships: list[str]
    nodes: Nodes[Self]

    # https://docs.python.org/3/reference/datamodel.html#customizing-class-creation
    # https://docs.python.org/3/library/functions.html#type
    # type(classname, superclasses, attributes_dict)

    # classname: A string representing the name of the class. This becomes the __name__ attribute.
    # superclasses: A tuple of the base classes the new class will inherit from. For a simple, standalone class, use (object,).
    # attributes_dict: A dictionary that serves as the class's namespace, containing the class attributes and methods (functions).
    def __init_subclass__(cls, **kwargs):
        super().__init_subclass__(**kwargs)
        cls._properties = []
        cls._relationships = []
        annotations = get_annotations(cls)
        node_attrs: dict[str, AsyncRelationshipDefinition | properties.Property] = {}
        logger.debug(
            f"Full __dict__ for {cls.__name__}: {'\n'.join(map(str, cls.__dict__.items()))}"
        )
        for attr_name, annotation in annotations.items():
            if typing.get_origin(annotation) is typing.Annotated:
                inner_annotation = typing.cast(
                    type, getattr(annotation, "__origin__", typing.Any)
                )
                metadata_list: Sequence = getattr(annotation, "__metadata__", [])
                if len(metadata_list) > 1:
                    raise TypeError(
                        f"Multiple metadata items found for Annotated attribute {attr_name}. Only one metadata item is supported."
                    )
                metadata = metadata_list[0] if metadata_list else None
                logger.debug(
                    f"Processing Annotated attribute: {attr_name}"
                    + f" with annotation: {annotation},"
                    + f" inner annotation: {inner_annotation},"
                    f" metadata: {metadata}"
                )
            else:
                # attr_type = cast(type, annotation)
                inner_annotation = annotation
                metadata = None
                logger.debug(
                    f"Processing attribute: {attr_name} with annotation: {inner_annotation}"
                )
            parsed_annotation = parse_node_annotation(inner_annotation)
            default_value = cls.__dict__.get(attr_name)
            # Property cannot cannot be required if there is a default value
            # Being not required is equivalent to having a default value of None
            logger.debug(parsed_annotation)
            match parsed_annotation:
                case RelType() as rel_type:
                    if default_value is not None:
                        raise ValueError(
                            f"Relationship attribute {attr_name} cannot have a default value."
                        )
                    constructed_relation = construct_relation_definition(
                        rel_type, metadata, attr_name
                    )
                    node_attrs[attr_name] = constructed_relation
                    cls._relationships.append(attr_name)
                case PropertyType() as property_type:
                    constructed_property = construct_property(
                        property_type, default_value, metadata
                    )
                    node_attrs[attr_name] = constructed_property
                    cls._properties.append(attr_name)
        # Confirm that all non-underscore-prefixed attributes are accounted for
        for attr_name in cls.__dict__.keys():
            if attr_name in cls._RESERVED_ATTRS:
                raise ValueError(f"Attribute name {attr_name} is reserved.")
            if attr_name.startswith("_"):
                continue
            if node_attrs.get(attr_name) is None:
                raise ValueError(f"Attribute {attr_name} not properly annotated.")
        cls._node_class = type(
            cls.__name__,
            (AsyncStructuredNode,),
            node_attrs,
        )
        cls.nodes = Nodes[Self](cls._node_class.nodes)

    def __init__(self, *args, **kwargs) -> None:
        self._node = self._node_class(*args, **kwargs)
