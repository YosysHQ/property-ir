from collections import deque
from logging import getLogger
from pathlib import Path

from hypothesis import Verbosity, given, settings
from ir.automata import (
    ExtendedReachabilityData,
    ReachabilityCondition,
    ReachabilityData,
    ReachabilityDict,
    SimpleReachabilityData,
    SimpleReachabilityDict,
    combine_bools,
    compute_reachability_data,
    prepare_container_for_automaton_translation,
    remove_all_subcalls,
    simple_to_automaton,
    simplify_reachability_data,
    sink_normalization,
    topological_order_one_step,
    unroll_aut_repeat_primitives,
    wrap_root_sink_in_or,
)
from ir.base import (
    ClockedProperty,
    ClockedSequence,
    FiniteAutomaton,
    IrContainer,
    NodeId,
    OmegaAutomaton,
    Property,
    PropertyIrNode,
    RawSExpr,
    Sequence,
)
from ir.parsing import parse_document, parse_raw_sexpr
from ir.primitives.automata_primitives import (
    AutAcc,
    AutAnd,
    AutCallEx,
    AutCallFirst,
    AutRead,
    AutRefuted,
    AutRepeat,
    AutRepeatUpTo,
    OmegaAcceptOn,
    OmegaAnd,
    OmegaCallAll,
    OmegaCallExStrong,
    OmegaCallExWeak,
    OmegaRejectOn,
    OmegaWeakRead,
)
from ir.primitives.bool_primitives import (
    ChangingGclk,
    Eq,
    FallingGclk,
    Ite,
    RisingGclk,
    Xor,
)
from ir.primitives.clocked_primitives import ClkPropOmega, ClkSeqAut
from ir.primitives.simple_primitives import (
    PropAcceptOn,
    PropAnd,
    PropFalse,
    PropNexttime,
    PropNot,
    PropOverlappedImplication,
    PropRefuted,
    PropRejectOn,
    PropStrongNexttime,
    PropStrongUntilWith,
    PropTrue,
    PropUntil,
    SeqFirstMatch,
    SeqIntersect,
    SeqNoMatch,
    SeqRepeat,
)
from pytest import raises

from tests.strategies import random_ir, random_ir_simple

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


def test_reachability_bools_simple():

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

    ext_reachability_data: ExtendedReachabilityData = compute_reachability_data(read_state, container)
    reachability_data: ReachabilityData = ext_reachability_data.reachability_data

    visualize = False
    output_directory: Path = Path('./output')
    if visualize:
        container.show_graph(output_directory / 'reachability_bools.png')

    logger.debug(reachability_data)

    declared_nodes: dict[NodeId, str] = {
        signal_a: 'a',
        signal_b: 'b'
    }

    assert len(reachability_data) == 3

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


def test_reachability_bools_or():

    doc_str: str = """(document
        (declare-input a)
        (declare-input b)
        (declare-input c)

        (declare true_sink (aut-true))
        (declare false_sink (aut-false))
        (declare consume_state (aut-consume c true_sink false_sink) )
        (declare read_state_1 (aut-read a consume_state false_sink ))
        (declare read_state_2 (aut-read b consume_state false_sink ))
        (declare or_state (aut-or read_state_1 read_state_2))

    )"""

    container: IrContainer = IrContainer()
    parse_document(parse_raw_sexpr(doc_str), container)

    or_state: NodeId = container.get_node_id_by_name('or_state')
    consume_state: NodeId = container.get_node_id_by_name('consume_state')
    true_sink: NodeId = container.get_node_id_by_name('true_sink')
    false_sink: NodeId = container.get_node_id_by_name('false_sink')
    signal_a: NodeId = container.get_node_id_by_name('a')
    signal_b: NodeId = container.get_node_id_by_name('b')
    signal_c: NodeId = container.get_node_id_by_name('c')

    ext_reachability_data: ExtendedReachabilityData = compute_reachability_data(or_state, container)
    reachability_data: ReachabilityData = ext_reachability_data.reachability_data

    visualize = False
    output_directory: Path = Path('./output')
    if visualize:
        container.show_graph(output_directory / 'reachability_bools.png')

    logger.debug(reachability_data)

    declared_nodes: dict[NodeId, str] = {
        signal_a: 'a',
        signal_b: 'b',
        signal_c: 'c',
    }

    assert len(reachability_data) == 3

    reach_dict1: ReachabilityDict = reachability_data[(or_state, 'initial')]
    assert len(reach_dict1) == 7

    cond1: ReachabilityCondition = reach_dict1[(false_sink, True)]
    cond2: ReachabilityCondition = reach_dict1[(consume_state, True)]
    cond3: ReachabilityCondition = reach_dict1[(consume_state, False)]

    assert isinstance(cond1, NodeId)
    assert isinstance(cond2, NodeId)
    assert isinstance(cond3, NodeId)

    cond1_sexpr: RawSExpr = container.generate_raw_sexpr_unnamed_root(cond1, declared_nodes)
    cond2_sexpr: RawSExpr = container.generate_raw_sexpr_unnamed_root(cond2, declared_nodes)
    cond3_sexpr: RawSExpr = container.generate_raw_sexpr_unnamed_root(cond3, declared_nodes)

    assert set(cond1_sexpr[1][1]).issuperset({'or'})
    assert {tuple(cond1_sexpr[2][1]), tuple(cond1_sexpr[3][1])} == {('not', 'a'), ('not', 'b')}

    assert set(cond2_sexpr[1][1]).issuperset({'or'})
    assert {frozenset(cond2_sexpr[2][1]), frozenset(cond2_sexpr[3][1])} == {frozenset(['and', 'a', 'c']), frozenset(['and', 'b', 'c'])}

    assert set(cond3_sexpr[1][1]).issuperset({'or'})
    assert set(cond3_sexpr[2][1]).issuperset({'and', 'a'}) or set(cond2_sexpr[2][1]).issuperset({'and', 'b'})
    assert set(cond3_sexpr[3][1]).issuperset({'and', 'a'}) or set(cond2_sexpr[3][1]).issuperset({'and', 'b'})
    assert set(cond3_sexpr[2][1]) != set(cond3_sexpr[3][1])
    assert cond3_sexpr[4][1] == ['not', 'c']
    assert cond3_sexpr[5][1] == ['not', 'c']

    reach_dict2: ReachabilityDict = reachability_data[(consume_state, True)]
    assert len(reach_dict2) == 1
    reach_dict3: ReachabilityDict = reachability_data[(consume_state, False)]
    assert len(reach_dict3) == 1

    cond4: ReachabilityCondition = reach_dict2[(true_sink, True)]
    assert cond4 == 'no_condition'
    cond5: ReachabilityCondition = reach_dict3[(false_sink, True)]
    assert cond5 == 'no_condition'


def test_reachability_bools_cycle():

    doc_str_aut: str = """(document
        (declare-input a)
        (declare-input b)
        (declare-input c)

        (declare-rec
            (declare false_sink (aut-false))
            (declare read_a (aut-read a read_b false_sink ))
            (declare read_b (aut-read b or_state false_sink ))
            (declare or_state (aut-or consume_true read_c))
            (declare consume_true (aut-consume (true) read_b false_sink) )
            (declare read_c (aut-read c acc_state false_sink ))
            (declare acc_state (aut-acc false_sink))
        )

    )"""

    doc_str_omega: str = """(document
        (declare-input a)
        (declare-input b)
        (declare-input c)

        (declare-rec
            (declare false_sink (omega-false))
            (declare read_a (omega-weak-read a read_b false_sink ))
            (declare read_b (omega-weak-read b or_state false_sink ))
            (declare or_state (omega-or consume_true read_c))
            (declare consume_true (omega-weak-consume (true) read_b false_sink) )
            (declare read_c (omega-weak-read c acc_state false_sink ))
            (declare acc_state (omega-true))
        )

    )"""

    for doc_str in [doc_str_aut, doc_str_omega]:

        container: IrContainer = IrContainer()
        parse_document(parse_raw_sexpr(doc_str), container)

        read_a: NodeId = container.get_node_id_by_name('read_a')
        consume_true: NodeId = container.get_node_id_by_name('consume_true')
        acc_state: NodeId = container.get_node_id_by_name('acc_state')
        false_sink: NodeId = container.get_node_id_by_name('false_sink')
        signal_a: NodeId = container.get_node_id_by_name('a')
        signal_b: NodeId = container.get_node_id_by_name('b')
        signal_c: NodeId = container.get_node_id_by_name('c')

        ext_reachability_data: ExtendedReachabilityData = compute_reachability_data(read_a, container)
        reachability_data: ReachabilityData = ext_reachability_data.reachability_data

        visualize = False
        output_directory: Path = Path('./output')
        if visualize:
            container.show_graph(output_directory / 'reachability_bools.png')

        logger.debug(reachability_data)

        declared_nodes: dict[NodeId, str] = {
            signal_a: 'a',
            signal_b: 'b',
            signal_c: 'c',
        }

        assert len(reachability_data) == 3

        reach_dict1: ReachabilityDict = reachability_data[(read_a, 'initial')]
        assert len(reach_dict1) == 11

        cond1: ReachabilityCondition = reach_dict1[consume_true, True]
        cond2: ReachabilityCondition = reach_dict1[consume_true, False]
        cond3: ReachabilityCondition = reach_dict1[acc_state, True]

        cond7: ReachabilityCondition = reach_dict1[false_sink, True]

        assert isinstance(cond1, NodeId)
        assert isinstance(cond2, NodeId)
        assert isinstance(cond3, NodeId)

        assert isinstance(cond7, NodeId)

        cond1_sexpr: RawSExpr = container.generate_raw_sexpr_unnamed_root(cond1, declared_nodes)
        cond2_sexpr: RawSExpr = container.generate_raw_sexpr_unnamed_root(cond2, declared_nodes)
        cond3_sexpr: RawSExpr = container.generate_raw_sexpr_unnamed_root(cond3, declared_nodes)
        cond7_sexpr: RawSExpr = container.generate_raw_sexpr_unnamed_root(cond7, declared_nodes)

        assert set(cond1_sexpr[1][1]).issuperset({'and', 'a', 'b'})
        assert cond1_sexpr[2][1] == ['constant', 'true']

        assert set(cond2_sexpr[1][1]).issuperset({'and', 'a', 'b'})
        assert cond2_sexpr[2][1][0] == 'not'
        assert cond2_sexpr[3][1] == ['constant', 'true']

        assert set(cond3_sexpr[1][1]) == {'and', 'a', 'b', 'c'}

        assert cond7_sexpr[1][1][0] == 'or'
        assert len(cond7_sexpr[1][1]) == 4

        reach_dict2: ReachabilityDict = reachability_data[(consume_true, True)]
        assert len(reach_dict2) == 9

        reach_dict3: ReachabilityDict = reachability_data[(consume_true, False)]
        assert len(reach_dict3) == 1
        assert reach_dict3[false_sink, True] == 'no_condition'

        cond4: ReachabilityCondition = reach_dict2[consume_true, True]
        cond5: ReachabilityCondition = reach_dict2[consume_true, False]
        cond6: ReachabilityCondition = reach_dict2[acc_state, True]

        assert isinstance(cond4, NodeId)
        assert isinstance(cond5, NodeId)
        assert isinstance(cond6, NodeId)

        cond4_sexpr: RawSExpr = container.generate_raw_sexpr_unnamed_root(cond4, declared_nodes)
        cond5_sexpr: RawSExpr = container.generate_raw_sexpr_unnamed_root(cond5, declared_nodes)
        cond6_sexpr: RawSExpr = container.generate_raw_sexpr_unnamed_root(cond6, declared_nodes)

        assert set(cond4_sexpr[1][1]).issuperset({'and', 'b'})
        assert cond4_sexpr[2][1] == ['constant', 'true']

        assert set(cond5_sexpr[1][1]).issuperset({'and', 'b'})
        assert cond5_sexpr[2][1][0] == 'not'
        assert cond5_sexpr[3][1] == ['constant', 'true']

        assert set(cond6_sexpr[1][1]) == {'and', 'b', 'c'}




def test_simplified_reachability_bools_simple():

    doc_str: str = """(document
        (declare-input a)
        (declare-input b)

        (declare true_sink (aut-true))
        (declare false_sink_1 (aut-false))
        (declare false_sink_2 (aut-false))
        (declare consume_state (aut-consume a true_sink false_sink_1) )
        (declare read_state (aut-read b consume_state false_sink_2))

    )"""

    container: IrContainer = IrContainer()
    parse_document(parse_raw_sexpr(doc_str), container)

    read_state: NodeId = container.get_node_id_by_name('read_state')
    consume_state: NodeId = container.get_node_id_by_name('consume_state')
    signal_a: NodeId = container.get_node_id_by_name('a')
    signal_b: NodeId = container.get_node_id_by_name('b')

    ext_reachability_data: ExtendedReachabilityData = compute_reachability_data(read_state, container)
    reachability_data: ReachabilityData = ext_reachability_data.reachability_data
    simplified_data: SimpleReachabilityData = simplify_reachability_data(container, ext_reachability_data)

    declared_nodes: dict[NodeId, str] = {
        signal_a: 'a',
        signal_b: 'b'
    }

    assert len(reachability_data) == 3

    reach_dict1: SimpleReachabilityDict = simplified_data[(read_state, 'initial')]
    assert len(reach_dict1) == 3

    logger.debug('reach_dict1: %s', reach_dict1)

    cond3: ReachabilityCondition = reach_dict1[(consume_state, True)]
    cond4: ReachabilityCondition = reach_dict1[(consume_state, False)]
    cond5: ReachabilityCondition = reach_dict1['false']

    assert isinstance(cond3, NodeId)
    assert isinstance(cond4, NodeId)
    assert isinstance(cond5, NodeId)

    cond3_sexpr: RawSExpr = container.generate_raw_sexpr_unnamed_root(cond3, declared_nodes)
    cond4_sexpr: RawSExpr = container.generate_raw_sexpr_unnamed_root(cond4, declared_nodes)
    cond5_sexpr: RawSExpr = container.generate_raw_sexpr_unnamed_root(cond5, declared_nodes)

    assert set(cond3_sexpr[1][1]) == {'and', 'a', 'b'}
    assert set(cond4_sexpr[1][1]).issuperset({'and', 'b'})
    assert cond4_sexpr[2][1] == ['not', 'a']
    assert cond5_sexpr[1][1] == ['not', 'b']

    reach_dict2: SimpleReachabilityDict = simplified_data[(consume_state, True)]
    assert len(reach_dict2) == 1
    assert reach_dict2['true'] == 'no_condition'
    reach_dict3: SimpleReachabilityDict = simplified_data[(consume_state, False)]
    assert len(reach_dict3) == 1
    assert reach_dict3['false'] == 'no_condition'


def test_simplified_reachability_bools_or():

    doc_str: str = """(document
        (declare-input a)
        (declare-input b)
        (declare-input c)

        (declare true_sink (aut-true))
        (declare false_sink_1 (aut-false))
        (declare false_sink_2 (aut-false))
        (declare false_sink_3 (aut-false))
        (declare consume_state (aut-consume c true_sink false_sink_1))
        (declare read_state_1 (aut-read a consume_state false_sink_2))
        (declare read_state_2 (aut-read b consume_state false_sink_3))
        (declare or_state (aut-or read_state_1 read_state_2))

    )"""

    container: IrContainer = IrContainer()
    parse_document(parse_raw_sexpr(doc_str), container)

    or_state: NodeId = container.get_node_id_by_name('or_state')
    consume_state: NodeId = container.get_node_id_by_name('consume_state')
    signal_a: NodeId = container.get_node_id_by_name('a')
    signal_b: NodeId = container.get_node_id_by_name('b')
    signal_c: NodeId = container.get_node_id_by_name('c')

    ext_reachability_data: ExtendedReachabilityData = compute_reachability_data(or_state, container)
    reachability_data: ReachabilityData = ext_reachability_data.reachability_data
    simplified_data: SimpleReachabilityData = simplify_reachability_data(container, ext_reachability_data)

    visualize = False
    output_directory: Path = Path('./output')
    if visualize:
        container.show_graph(output_directory / 'reachability_bools.png')

    logger.debug(reachability_data)

    declared_nodes: dict[NodeId, str] = {
        signal_a: 'a',
        signal_b: 'b',
        signal_c: 'c',
    }

    assert len(reachability_data) == 3

    reach_dict1: SimpleReachabilityDict = simplified_data[(or_state, 'initial')]
    assert len(reach_dict1) == 3

    cond1: ReachabilityCondition = reach_dict1['false']
    cond2: ReachabilityCondition = reach_dict1[(consume_state, True)]
    cond3: ReachabilityCondition = reach_dict1[(consume_state, False)]

    assert isinstance(cond1, NodeId)
    assert isinstance(cond2, NodeId)
    assert isinstance(cond3, NodeId)

    cond1_sexpr: RawSExpr = container.generate_raw_sexpr_unnamed_root(cond1, declared_nodes)
    cond2_sexpr: RawSExpr = container.generate_raw_sexpr_unnamed_root(cond2, declared_nodes)
    cond3_sexpr: RawSExpr = container.generate_raw_sexpr_unnamed_root(cond3, declared_nodes)

    assert set(cond1_sexpr[1][1]).issuperset({'or'})
    assert {tuple(cond1_sexpr[2][1]), tuple(cond1_sexpr[3][1])} == {('not', 'a'), ('not', 'b')}

    assert set(cond2_sexpr[1][1]).issuperset({'or'})
    assert {frozenset(cond2_sexpr[2][1]), frozenset(cond2_sexpr[3][1])} == {frozenset(['and', 'a', 'c']), frozenset(['and', 'b', 'c'])}

    assert set(cond3_sexpr[1][1]).issuperset({'or'})
    assert set(cond3_sexpr[2][1]).issuperset({'and', 'a'}) or set(cond2_sexpr[2][1]).issuperset({'and', 'b'})
    assert set(cond3_sexpr[3][1]).issuperset({'and', 'a'}) or set(cond2_sexpr[3][1]).issuperset({'and', 'b'})
    assert cond3_sexpr[4][1] == ['not', 'c']
    assert cond3_sexpr[5][1] == ['not', 'c']


def test_simplified_reachability_bools_cycle():

    doc_str_aut: str = """(document
        (declare-input a)
        (declare-input b)
        (declare-input c)

        (declare-rec
            (declare read_a (aut-read a read_b (aut-false) ))
            (declare read_b (aut-read b or_state acc_state_2 ))
            (declare or_state (aut-or consume_true read_c))
            (declare consume_true (aut-consume (true) read_b (aut-false)) )
            (declare read_c (aut-read c acc_state_1 (aut-false) ))
            (declare acc_state_1 (aut-acc (aut-false)))
            (declare acc_state_2 (aut-acc (aut-false)))
        )

    )"""

    doc_str_omega: str = """(document
        (declare-input a)
        (declare-input b)
        (declare-input c)

        (declare-rec
            (declare false_sink (omega-false))
            (declare read_a (omega-weak-read a read_b (omega-false) ))
            (declare read_b (omega-weak-read b or_state acc_state_2 ))
            (declare or_state (omega-or consume_true read_c))
            (declare consume_true (omega-weak-consume (true) read_b (omega-false)) )
            (declare read_c (omega-weak-read c acc_state_1 (omega-false) ))
            (declare acc_state_1 (omega-true))
            (declare acc_state_2 (omega-true))
        )

    )"""

    for doc_str in [doc_str_aut, doc_str_omega]:

        container: IrContainer = IrContainer()
        parse_document(parse_raw_sexpr(doc_str), container)

        read_a: NodeId = container.get_node_id_by_name('read_a')
        consume_true: NodeId = container.get_node_id_by_name('consume_true')
        signal_a: NodeId = container.get_node_id_by_name('a')
        signal_b: NodeId = container.get_node_id_by_name('b')
        signal_c: NodeId = container.get_node_id_by_name('c')

        ext_reachability_data: ExtendedReachabilityData = compute_reachability_data(read_a, container)
        reachability_data: ReachabilityData = ext_reachability_data.reachability_data
        simplified_data: SimpleReachabilityData = simplify_reachability_data(container, ext_reachability_data)

        visualize = False
        output_directory: Path = Path('./output')
        if visualize:
            container.show_graph(output_directory / 'reachability_bools.png')

        logger.debug(reachability_data)

        declared_nodes: dict[NodeId, str] = {
            signal_a: 'a',
            signal_b: 'b',
            signal_c: 'c',
        }

        assert len(reachability_data) == 3

        reach_dict1: SimpleReachabilityDict = simplified_data[(read_a, 'initial')]
        assert len(reach_dict1) == 4

        cond1: ReachabilityCondition = reach_dict1[consume_true, True]
        cond2: ReachabilityCondition = reach_dict1[consume_true, False]
        if doc_str == doc_str_aut:
            cond3: ReachabilityCondition = reach_dict1['acc']
        else:
            cond3: ReachabilityCondition = reach_dict1['true']
        cond7: ReachabilityCondition = reach_dict1['false']

        assert isinstance(cond1, NodeId)
        assert isinstance(cond2, NodeId)
        assert isinstance(cond3, NodeId)

        assert isinstance(cond7, NodeId)

        cond1_sexpr: RawSExpr = container.generate_raw_sexpr_unnamed_root(cond1, declared_nodes)
        cond2_sexpr: RawSExpr = container.generate_raw_sexpr_unnamed_root(cond2, declared_nodes)
        cond3_sexpr: RawSExpr = container.generate_raw_sexpr_unnamed_root(cond3, declared_nodes)

        cond7_sexpr: RawSExpr = container.generate_raw_sexpr_unnamed_root(cond7, declared_nodes)

        assert set(cond1_sexpr[1][1]).issuperset({'and', 'a', 'b'})
        assert cond1_sexpr[2][1] == ['constant', 'true']

        assert set(cond2_sexpr[1][1]).issuperset({'and', 'a', 'b'})
        assert cond2_sexpr[2][1][0] == 'not'
        assert cond2_sexpr[3][1] == ['constant', 'true']

        assert set(cond3_sexpr[1][1]).issuperset({'or'})
        assert set(cond3_sexpr[2][1]).issuperset({'and', 'a'}) or set(cond2_sexpr[2][1]).issuperset({'and', 'a', 'b', 'c'})
        assert set(cond3_sexpr[3][1]).issuperset({'and', 'a'}) or set(cond2_sexpr[3][1]).issuperset({'and', 'a', 'b', 'c'})

        assert cond7_sexpr[1][1][0] == 'or'
        assert len(cond7_sexpr[1][1]) == 3

        reach_dict2: SimpleReachabilityDict = simplified_data[(consume_true, True)]
        assert len(reach_dict2) == 4

        reach_dict3: SimpleReachabilityDict = simplified_data[(consume_true, False)]
        assert len(reach_dict3) == 1
        assert reach_dict3['false'] == 'no_condition'

        cond4: ReachabilityCondition = reach_dict2[consume_true, True]
        cond5: ReachabilityCondition = reach_dict2[consume_true, False]
        if doc_str == doc_str_aut:
            cond6: ReachabilityCondition = reach_dict2['acc']
        else:
            cond6: ReachabilityCondition = reach_dict2['true']

        assert isinstance(cond4, NodeId)
        assert isinstance(cond5, NodeId)
        assert isinstance(cond6, NodeId)

        cond4_sexpr: RawSExpr = container.generate_raw_sexpr_unnamed_root(cond4, declared_nodes)
        cond5_sexpr: RawSExpr = container.generate_raw_sexpr_unnamed_root(cond5, declared_nodes)
        cond6_sexpr: RawSExpr = container.generate_raw_sexpr_unnamed_root(cond6, declared_nodes)

        assert set(cond6_sexpr[1][1]).issuperset({'or'})
        assert set(cond6_sexpr[2][1]) == {'and', 'b', 'c'} or cond6_sexpr[2][1] == ['not', 'b']
        assert set(cond6_sexpr[3][1]) == {'and', 'b', 'c'} or cond6_sexpr[2][1] == ['not', 'b']
        assert set(cond6_sexpr[2][1]) != set(cond6_sexpr[3][1])

        assert set(cond4_sexpr[1][1]).issuperset({'and', 'b'})
        assert cond4_sexpr[2][1] == ['constant', 'true']

        assert set(cond5_sexpr[1][1]).issuperset({'and', 'b'})
        assert cond5_sexpr[2][1][0] == 'not'
        assert cond5_sexpr[3][1] == ['constant', 'true']



forbidden_aut_primitives = (AutAnd, AutCallEx, AutCallFirst, AutRefuted, AutRepeat, AutRepeatUpTo, AutAcc)
forbidden_omega_primitives = (OmegaAnd, OmegaAcceptOn, OmegaRejectOn, OmegaCallAll, OmegaCallExStrong, OmegaCallExWeak)

@settings(verbosity=Verbosity.verbose, max_examples=50, deadline=500)
@given(random_ir(final_node_type=OmegaWeakRead,
    primitive_filter=lambda node_type: not issubclass(node_type, forbidden_omega_primitives + (FiniteAutomaton, ClockedProperty, ClockedSequence, Property, Sequence))))
def test_reachability_bools_random_no_error_omega(doc):
    container: IrContainer = IrContainer()
    parse_document(parse_raw_sexpr(doc), container)
    ext_reachability_data: ExtendedReachabilityData = compute_reachability_data(container.directives[0].node_id, container)
    assert len(ext_reachability_data.reachability_data) >= 1
    simplify_reachability_data(container, ext_reachability_data)

@settings(verbosity=Verbosity.verbose, max_examples=50, deadline=500)
@given(random_ir(final_node_type=AutRead,
    primitive_filter=lambda node_type: not issubclass(node_type, forbidden_aut_primitives + (OmegaAutomaton, ClockedProperty, ClockedSequence, Property, Sequence))))
def test_reachability_bools_random_no_error_finite(doc):
    container: IrContainer = IrContainer()
    parse_document(parse_raw_sexpr(doc), container)
    ext_reachability_data = compute_reachability_data(container.directives[0].node_id, container)
    assert len(ext_reachability_data.reachability_data) >= 1
    simplify_reachability_data(container, ext_reachability_data)


forbidden_primitives = (
            Xor, Ite, Eq, ChangingGclk, RisingGclk, FallingGclk,
            PropTrue, PropFalse, SeqNoMatch,
            PropNot,
            PropAnd, PropUntil, PropStrongUntilWith, SeqIntersect, # requires alternation removal
            PropRefuted,
            PropAcceptOn, PropRejectOn,
            PropNexttime, PropStrongNexttime,
            PropOverlappedImplication,
            SeqFirstMatch, # requires determinization
            SeqRepeat, # examples getting very large with this
            FiniteAutomaton, OmegaAutomaton, ClockedProperty, ClockedSequence
        )

def check_random_constructed_automaton_reachability(doc: str):
    input_container: IrContainer = IrContainer()
    parse_document(parse_raw_sexpr(doc), input_container)
    prepare_container_for_automaton_translation(input_container)
    output_container: IrContainer = simple_to_automaton(input_container)

    visualize = False
    output_directory: Path = Path('./output')

    unroll_aut_repeat_primitives(output_container)
    output_container.bypass_placeholders()

    len_before_automaton_construction: int = len(input_container.nodes)
    len_before_subcall_removal: int = len(output_container.nodes)

    if visualize:
        output_container.show_graph(output_directory / 'output_before_subcall_removal.png')

    remove_all_subcalls(output_container)

    len_after_subcall_removal: int = len(output_container.nodes)

    input_container.canonical_id_renaming(remove_unreachable_declared_nodes=True)
    output_container.canonical_id_renaming(remove_unreachable_declared_nodes=True)

    len_after_subcall_removal_trimmed: int = len(output_container.nodes)

    if visualize:
        input_container.show_graph(output_directory / 'input_constr_reach.png')
        output_container.show_graph(output_directory / 'output_constr_reach.png')

    sink_normalization(output_container)

    len_after_sink_normalization: int = len(output_container.nodes)
    output_container.canonical_id_renaming(remove_unreachable_declared_nodes=True)
    len_after_sink_normalization_trimmed: int = len(output_container.nodes)

    wrap_root_sink_in_or(output_container)
    root_node_id2: NodeId = output_container.get_sink_nodes()[0]
    root_node2: PropertyIrNode = output_container[root_node_id2]
    assert isinstance(root_node2, (ClkPropOmega, ClkSeqAut))
    automaton_root_id: NodeId = root_node2.child
    raw_sexpr = output_container.output_container()
    logger.debug(raw_sexpr)
    ext_reachability_data = compute_reachability_data(automaton_root_id, output_container)
    simple_reach_data: SimpleReachabilityData = simplify_reachability_data(output_container, ext_reachability_data)

    logger.debug('Input: %s', doc)
    logger.debug('Nodes in container before automaton construction: %s', len_before_automaton_construction)
    logger.debug('Nodes in container before subcall removal: %s', len_before_subcall_removal)
    logger.debug('Nodes in container after subcall removal: %s', len_after_subcall_removal)
    logger.debug('Nodes in container after subcall removal (trimmed): %s', len_after_subcall_removal_trimmed)
    logger.debug('Nodes in container after sink normalization: %s', len_after_sink_normalization)
    logger.debug('Nodes in container after sink normalization (trimmed): %s', len_after_sink_normalization_trimmed)
    logger.debug('Start nodes in simple_reach_data: %s', len(simple_reach_data))


@settings(max_examples=50, deadline=10000)
@given(random_ir_simple(final_node_type=Property,
    primitive_filter=lambda node_type:
        not issubclass(node_type, forbidden_primitives),
    ))
def test_random_constructed_automaton_reachability_omega_no_error(doc: str):
    check_random_constructed_automaton_reachability(doc)

@settings(max_examples=50, deadline=10000)
@given(random_ir_simple(final_node_type=Sequence,
    primitive_filter=lambda node_type:
        not issubclass(node_type, forbidden_primitives + (Property,)),
    ))
def test_random_constructed_automaton_reachability_aut_no_error(doc: str):
    check_random_constructed_automaton_reachability(doc)


def check_wrap_in_or(input_doc: str, output_doc: str):

    input_container: IrContainer = IrContainer()
    output_container: IrContainer = IrContainer()
    parse_document(parse_raw_sexpr(input_doc), input_container)
    parse_document(parse_raw_sexpr(output_doc), output_container)
    sink_normalization(input_container)
    wrap_root_sink_in_or(input_container)
    input_container.canonical_id_renaming()
    output_container.canonical_id_renaming()

    visualize = False
    output_directory: Path = Path('./output')
    if visualize:
        input_container.show_graph(output_directory / 'output_wrap_in_or.png')
        output_container.show_graph(output_directory / 'expected_output_wrap_in_or.png')

    assert input_container == output_container


def test_wrap_root_node_in_or_without_sink_normalization():

    input_doc: str = """(document

        (declare-rec
            (declare omega_true (omega-true))
            (declare omega_false (omega-false))
            (declare aut_true (aut-true))
            (declare aut_false (aut-false))
        )

        (parse-sexpr omega_true)
        (parse-sexpr omega_false)
        (parse-sexpr aut_true)
        (parse-sexpr aut_false)

        (assert-property (clk-prop-omega omega_true))
        (assert-property (clk-prop-omega omega_false))
        (cover-sequence (clk-seq-aut aut_true))
        (cover-sequence (clk-seq-aut aut_false))

    )"""

    output_doc: str = """(document

        (declare-rec
            (declare omega_true (omega-true))
            (declare omega_false (omega-false))
            (declare aut_true (aut-true))
            (declare aut_false (aut-false))
        )

        (parse-sexpr (omega-or omega_true))
        (parse-sexpr (omega-or omega_false))
        (parse-sexpr (aut-or aut_true))
        (parse-sexpr (aut-or aut_false))

        (assert-property (clk-prop-omega (omega-or omega_true)))
        (assert-property (clk-prop-omega (omega-or omega_false)))
        (cover-sequence (clk-seq-aut (aut-or aut_true)))
        (cover-sequence (clk-seq-aut (aut-or aut_false)))

    )"""

    check_wrap_in_or(input_doc, output_doc)


def test_wrap_root_node_in_or_with_sink_normalization():

    input_doc: str = """(document
        (declare-input a)
        (declare-input b)

        (declare-rec (declare aut_or_4
            (aut-consume a
                (aut-or aut_or_4 (aut-consume b (aut-acc (aut-false)) (aut-consume a (aut-false) (aut-false))))
                (aut-false)
            )
        ))

        (declare-rec (declare aut_and_5
            (aut-and
                (aut-consume a (aut-acc (aut-false)) (aut-false))
                (aut-consume a (aut-consume b (aut-acc (aut-false)) (aut-false)) (aut-false))
            )
        ))

        (cover-sequence (clk-seq-aut aut_or_4))
        (cover-sequence (clk-seq-aut aut_and_5))

    )"""

    output_doc: str = """(document
        (declare-input a)
        (declare-input b)

        (declare-rec (declare aut_or_4
            (aut-consume a
                (aut-or aut_or_4 (aut-consume b (aut-acc (aut-false)) (aut-false)))
                (aut-false)
            )
        ))

        (declare aut_and_5 (aut-false))

        (cover-sequence (clk-seq-aut aut_or_4))
        (cover-sequence (clk-seq-aut (aut-or aut_and_5)))

    )"""

    check_wrap_in_or(input_doc, output_doc)
