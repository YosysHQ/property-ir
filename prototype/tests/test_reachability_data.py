from collections import deque
from logging import getLogger
from pathlib import Path

from ir.automata import (
    ReachabilityCondition,
    ReachabilityData,
    ReachabilityDict,
    combine_bools,
    compute_reachability_data,
    topological_order_one_step,
)
from ir.base import IrContainer, NodeId, RawSExpr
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
            (omega-weak-consume-acc (true)
                omega1
                (omega-false)
            )
        ))

        (declare-rec
            (declare start1 (omega-or path1 path2))
            (declare path1 (omega-weak-read a branch1 (omega-false)))
            (declare path2 (omega-weak-read b branch2 (omega-false)))
            (declare branch1 (omega-weak-consume (true) start1 (omega-false)))
            (declare branch2 (omega-weak-consume (true) start1 (omega-false)))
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

    omega1: NodeId = container.get_node_id_by_name('omega1')

    with raises(ValueError, match='Encountered cycle without'):
        topological_order_one_step(omega1, container, set(), set())


def test_topological_order_forbidden_aut_acc_successor():

    doc_str: str = """(document
        (declare-input a)

        (declare aut1 (aut-read a (aut-acc (aut-consume (true) (aut-true) (aut-false))) (aut-false) ))

    )"""

    container: IrContainer = IrContainer()
    parse_document(parse_raw_sexpr(doc_str), container)

    aut1: NodeId = container.get_node_id_by_name('aut1')

    with raises(AssertionError, match='Encountered aut-acc with'):
        topological_order_one_step(aut1, container, set(), set())


def test_combine_bools():

    doc_str: str = """(document
        (declare-input a)
        (declare-input b)
        (declare-input c)

        (declare a_and_b (and a b))
        (declare a_or_b (or a b))

    )"""

    container: IrContainer = IrContainer()
    parse_document(parse_raw_sexpr(doc_str), container)

    a: NodeId = container.get_node_id_by_name('a')
    b: NodeId = container.get_node_id_by_name('b')
    c: NodeId = container.get_node_id_by_name('c')
    a_and_b: NodeId = container.get_node_id_by_name('a_and_b')
    a_or_b: NodeId = container.get_node_id_by_name('a_or_b')

    declared_nodes: dict[NodeId, str] = {
        a: 'a',
        b: 'b',
        c: 'c',
        a_and_b: 'a_and_b',
        a_or_b: 'a_or_b'
    }

    condition1: ReachabilityCondition = combine_bools(container=container, lhs_stored=a, rhs_condition=b, rhs_stored=None)
    assert isinstance(condition1, NodeId)
    condition1_raw_sexpr: RawSExpr = container.generate_raw_sexpr_unnamed_root(condition1, declared_nodes)
    assert set(condition1_raw_sexpr[1][1]) == {'and', 'a', 'b'}

    condition2: ReachabilityCondition = combine_bools(container=container, lhs_stored=a, rhs_condition=None, rhs_stored=b)
    assert isinstance(condition2, NodeId)
    condition2_raw_sexpr: RawSExpr = container.generate_raw_sexpr_unnamed_root(condition2, declared_nodes)
    assert set(condition2_raw_sexpr[1][1]) == {'or', 'a', 'b'}

    condition3: ReachabilityCondition = combine_bools(container=container, lhs_stored=a, rhs_condition=c, rhs_stored=b)
    assert isinstance(condition3, NodeId)
    condition3_raw_sexpr: RawSExpr = container.generate_raw_sexpr_unnamed_root(condition3, declared_nodes)
    assert set(condition3_raw_sexpr[1][1]).issuperset({'or', 'b'})
    assert set(condition3_raw_sexpr[2][1]) == ({'and', 'a', 'c'})

    condition4: ReachabilityCondition = combine_bools(container=container, lhs_stored=a, rhs_condition=c, rhs_stored=a_or_b)
    assert isinstance(condition4, NodeId)
    condition4_raw_sexpr: RawSExpr = container.generate_raw_sexpr_unnamed_root(condition4, declared_nodes)
    assert set(condition4_raw_sexpr[1][1]).issuperset({'or', 'b', 'a'})
    assert set(condition4_raw_sexpr[2][1]) == ({'and', 'a', 'c'})

    condition5: ReachabilityCondition = combine_bools(container=container, lhs_stored=a_and_b, rhs_condition=c, rhs_stored=b)
    assert isinstance(condition5, NodeId)
    condition5_raw_sexpr: RawSExpr = container.generate_raw_sexpr_unnamed_root(condition5, declared_nodes)
    assert set(condition5_raw_sexpr[1][1]).issuperset({'or', 'b'})
    assert set(condition5_raw_sexpr[2][1]) == ({'and', 'a', 'c', 'b'})

    condition6: ReachabilityCondition = combine_bools(container=container, lhs_stored='no_condition', rhs_condition=c, rhs_stored=None)
    assert isinstance(condition6, NodeId)
    condition6_raw_sexpr: RawSExpr = container.generate_raw_sexpr_unnamed_root(condition6, declared_nodes)
    assert condition6_raw_sexpr == 'c'

    condition7: ReachabilityCondition = combine_bools(container=container, lhs_stored='no_condition', rhs_condition=c, rhs_stored=None, polarity=False)
    assert isinstance(condition7, NodeId)
    condition7_raw_sexpr: RawSExpr = container.generate_raw_sexpr_unnamed_root(condition7, declared_nodes)
    assert set(condition7_raw_sexpr[1][1]) == {'not', 'c'}

    condition8: ReachabilityCondition = combine_bools(container=container, lhs_stored='no_condition', rhs_condition=c, rhs_stored=b)
    assert isinstance(condition8, NodeId)
    condition8_raw_sexpr: RawSExpr = container.generate_raw_sexpr_unnamed_root(condition8, declared_nodes)
    assert condition8_raw_sexpr == 'c' # if there is something in rhs_stored, that already subsumes rhs_condition
    # so it is sufficient to return rhs_condition here

    condition9: ReachabilityCondition = combine_bools(container=container, lhs_stored=a, rhs_condition=None, rhs_stored='no_condition')
    assert condition9 == 'no_condition'

    condition10: ReachabilityCondition = combine_bools(container=container, lhs_stored='no_condition', rhs_condition=None, rhs_stored=a)
    assert condition10 == 'no_condition'

    condition11: ReachabilityCondition = combine_bools(container=container, lhs_stored='no_condition', rhs_condition=None, rhs_stored='no_condition')
    assert condition11 == 'no_condition'


def test_reachability_bools1():

    doc_str: str = """(document
        (declare-input a)
        (declare-input b)

        (declare true_sink (aut-true))
        (declare false_sink (aut-false))
        (declare consume_state (aut-consume a true_sink false_sink) )
        (declare read_state (aut-read b consume_state false_sink ))

    )"""

    container: IrContainer = IrContainer()
    parse_document(parse_raw_sexpr(doc_str), container)

    read_state: NodeId = container.get_node_id_by_name('read_state')
    consume_state: NodeId = container.get_node_id_by_name('consume_state')
    true_sink: NodeId = container.get_node_id_by_name('true_sink')
    false_sink: NodeId = container.get_node_id_by_name('false_sink')
    signal_a: NodeId = container.get_node_id_by_name('a')
    signal_b: NodeId = container.get_node_id_by_name('b')

    reachability_data: ReachabilityData = compute_reachability_data(read_state, container)

    visualize = False
    output_directory: Path = Path('./output')
    if visualize:
        container.show_graph(output_directory / 'reachability_bools.png')

    logger.debug(reachability_data)

    declared_nodes: dict[NodeId, str] = {
        signal_a: 'a',
        signal_b: 'b'
    }

    reach_dict1: ReachabilityDict = reachability_data[(read_state, 'initial')]
    assert len(reach_dict1) == 5

    cond1: ReachabilityCondition = reach_dict1[(read_state, True)]
    cond2: ReachabilityCondition = reach_dict1[(read_state, False)]
    cond3: ReachabilityCondition = reach_dict1[(consume_state, True)]
    cond4: ReachabilityCondition = reach_dict1[(consume_state, False)]
    cond5: ReachabilityCondition = reach_dict1[(false_sink, True)]

    assert isinstance(cond1, NodeId)
    assert isinstance(cond2, NodeId)
    assert isinstance(cond3, NodeId)
    assert isinstance(cond4, NodeId)
    assert isinstance(cond5, NodeId)

    cond1_sexpr: RawSExpr = container.generate_raw_sexpr_unnamed_root(cond1, declared_nodes)
    cond2_sexpr: RawSExpr = container.generate_raw_sexpr_unnamed_root(cond2, declared_nodes)
    cond3_sexpr: RawSExpr = container.generate_raw_sexpr_unnamed_root(cond3, declared_nodes)
    cond4_sexpr: RawSExpr = container.generate_raw_sexpr_unnamed_root(cond4, declared_nodes)
    cond5_sexpr: RawSExpr = container.generate_raw_sexpr_unnamed_root(cond5, declared_nodes)

    assert cond1_sexpr == 'b'
    assert cond2_sexpr[1][1] == ['not', 'b']
    assert set(cond3_sexpr[1][1]) == {'and', 'a', 'b'}
    assert set(cond4_sexpr[1][1]).issuperset({'and', 'b'})
    assert cond4_sexpr[2][1] == ['not', 'a']
    assert cond5_sexpr[1][1] == ['not', 'b']

    reach_dict2: ReachabilityDict = reachability_data[(consume_state, True)]
    assert len(reach_dict2) == 1
    assert reach_dict2[true_sink, True] == 'no_condition'
    reach_dict3: ReachabilityDict = reachability_data[(consume_state, False)]
    assert len(reach_dict3) == 1
    assert reach_dict3[false_sink, True] == 'no_condition'
