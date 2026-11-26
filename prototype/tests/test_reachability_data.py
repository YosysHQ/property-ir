from collections import deque
from logging import getLogger
from pathlib import Path

from ir.automata import topological_order_one_step
from ir.base import IrContainer, NodeId
from ir.parsing import parse_document, parse_raw_sexpr
from pytest import raises

logger = getLogger(__name__)


def test_topological_order_one_step():

    doc_str: str = """(document
        (declare-input a)
        (declare-input b)
        (declare-input c)

        (declare aut1 (aut-true))
        (declare aut2 (aut-read a (aut-true) (aut-false) ))

        (declare-rec (declare omega1
            (omega-weak-consume-acc a
                omega1
                (omega-false)
            )
        ))

        (declare-rec
            (declare start1 (omega-or path1 path2))
            (declare path1 (omega-weak-read a branch1 (omega-false)))
            (declare path2 (omega-weak-read b branch2 (omega-false)))
            (declare branch1 (omega-weak-consume a start1 (omega-false)))
            (declare branch2 (omega-weak-consume b start1 (omega-false)))
        )


        (declare-rec
            (declare start2 (omega-or path3 path4))
            (path3 (omega-weak-read a or2 (omega-false)))
            (path4 (omega-weak-read b or2 (omega-false)))
            (declare or2 (omega-or branch3 branch4))
            (declare branch3 (omega-weak-read a end2 (omega-false)))
            (declare branch4 (omega-weak-read b end2 (omega-false)))
            (declare end2 (omega-true))
        )

        (declare-rec
            (declare start3 (aut-read a or3 (aut-false)))
            (declare or3 (aut-or succ1 succ2))
            (declare succ1 (aut-read b succ3 (aut-false)))
            (declare succ2 (aut-read b aut_cycle (aut-false)))
            (declare aut_cycle (aut-consume (true) or3 (aut-false)))
            (declare succ3 (aut-read c aut_acc (aut-false)))
            (declare aut_acc (aut-acc (aut-false)))
        )

    )"""

    container: IrContainer = IrContainer()
    parse_document(parse_raw_sexpr(doc_str), container)
    container.canonical_id_renaming()

    aut1: NodeId = container.get_node_id_by_name('aut1')
    aut2: NodeId = container.get_node_id_by_name('aut2')
    omega1: NodeId = container.get_node_id_by_name('omega1')

    start1: NodeId = container.get_node_id_by_name('start1')
    path1: NodeId = container.get_node_id_by_name('path1')
    path2: NodeId = container.get_node_id_by_name('path2')
    branch1: NodeId = container.get_node_id_by_name('branch1')
    branch2: NodeId = container.get_node_id_by_name('branch2')

    start2: NodeId = container.get_node_id_by_name('start2')
    or2: NodeId = container.get_node_id_by_name('or2')

    start3: NodeId = container.get_node_id_by_name('start3')
    or3: NodeId = container.get_node_id_by_name('or3')
    aut_cycle: NodeId = container.get_node_id_by_name('aut_cycle')

    visualize = False
    output_directory: Path = Path('./output')
    if visualize:
        container.show_graph(output_directory / 'topological_order.png')

    order1: deque[NodeId] = topological_order_one_step(aut1, container, set(), set())
    order2: deque[NodeId] = topological_order_one_step(aut2, container, set(), set())
    order3: deque[NodeId] = topological_order_one_step(omega1, container, set(), set())

    order4: deque[NodeId] = topological_order_one_step(start1, container, set(), set())
    order5: deque[NodeId] = topological_order_one_step(branch1, container, set(), set())
    order6: deque[NodeId] = topological_order_one_step(branch2, container, set(), set())

    order7: deque[NodeId] = topological_order_one_step(start2, container, set(), set())

    order8: deque[NodeId] = topological_order_one_step(start3, container, set(), set())
    order9: deque[NodeId] = topological_order_one_step(aut_cycle, container, set(), set())

    assert container.merged_nodes.find(order1[0]) == container.merged_nodes.find(aut1)
    assert len(order1) == 1
    assert container.merged_nodes.find(order2[0]) == container.merged_nodes.find(aut2)
    assert len(order2) == 1
    assert container.merged_nodes.find(order3[0]) == container.merged_nodes.find(omega1)
    assert len(order3) == 1

    assert len(order4) == 3
    assert container.merged_nodes.find(order4[0]) == container.merged_nodes.find(start1)
    assert len(order5) == 4
    assert container.merged_nodes.find(order5[0]) == container.merged_nodes.find(branch1)
    assert container.merged_nodes.find(order5[1]) == container.merged_nodes.find(start1)
    assert container.merged_nodes.find(order5[2]) == container.merged_nodes.find(path1) or \
        container.merged_nodes.find(order5[2]) == container.merged_nodes.find(path2)
    assert container.merged_nodes.find(order5[3]) == container.merged_nodes.find(path1) or \
        container.merged_nodes.find(order5[3]) == container.merged_nodes.find(path2)
    assert len(order6) == 4
    assert container.merged_nodes.find(order6[0]) == container.merged_nodes.find(branch2)
    assert container.merged_nodes.find(order6[1]) == container.merged_nodes.find(start1)
    assert container.merged_nodes.find(order6[2]) == container.merged_nodes.find(path1) or \
        container.merged_nodes.find(order6[2]) == container.merged_nodes.find(path2)
    assert container.merged_nodes.find(order6[3]) == container.merged_nodes.find(path1) or \
        container.merged_nodes.find(order6[3]) == container.merged_nodes.find(path2)

    assert len(order7) == 6
    assert container.merged_nodes.find(order7[0]) == container.merged_nodes.find(start2)
    assert container.merged_nodes.find(order7[3]) == container.merged_nodes.find(or2)

    assert len(order8) == 5
    assert container.merged_nodes.find(order8[0]) == container.merged_nodes.find(start3)
    assert container.merged_nodes.find(order8[1]) == container.merged_nodes.find(or3)
    logger.debug(order9)
    assert len(order9) == 5
    assert container.merged_nodes.find(order9[1]) == container.merged_nodes.find(or3)


def test_topological_order_forbidden_cycle():

    doc_str: str = """(document
        (declare-input a)

        (declare-rec (declare omega1
            (omega-weak-read a
                (omega-weak-read a omega1 (omega-false))
                (omega-false)
            )
        ))
    )"""

    container: IrContainer = IrContainer()
    parse_document(parse_raw_sexpr(doc_str), container)
    container.canonical_id_renaming()

    omega1: NodeId = container.get_node_id_by_name('omega1')

    with raises(ValueError, match='Encountered cycle without'):
        topological_order_one_step(omega1, container, set(), set())



def test_topological_order_forbidden_aut_acc_successor():

    doc_str: str = """(document
        (declare-input a)

        (declare aut1 (aut-read a (aut-acc (aut-consume a (aut-true) (aut-false))) (aut-false) ))

    )"""

    container: IrContainer = IrContainer()
    parse_document(parse_raw_sexpr(doc_str), container)
    container.canonical_id_renaming()

    aut1: NodeId = container.get_node_id_by_name('aut1')

    with raises(AssertionError, match='Encountered aut-acc with'):
        topological_order_one_step(aut1, container, set(), set())
