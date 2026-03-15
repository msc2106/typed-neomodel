import logging
from enum import StrEnum
from typing import Annotated

from typed_neomodel import BaseNodeModel
from typed_neomodel.base_node_model import RelField

logger = logging.getLogger("typed_neomodel")
logger.addHandler(logging.StreamHandler())


def main():
    logger.setLevel(logging.DEBUG)

    class Dummy:
        pass

    class ExEnum(StrEnum):
        OPTION_A = "option_a"
        OPTION_B = "option_b"

    class TestModel(BaseNodeModel):
        ex_str: str | None = "default"
        ex_annotated_str: Annotated[str, "SomeAnnotation", "AnotherMetadata", Dummy()]
        ex_list: list[int]
        ex_annotated_list: Annotated[list[float], "ListMetadata"]
        ex_enum: ExEnum
        not_annotated = 0
        foo: int = RelField()
        # rel: TypedRel

    t = TestModel()
    t.foo


if __name__ == "__main__":
    main()
