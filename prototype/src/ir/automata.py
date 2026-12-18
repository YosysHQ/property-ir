from collections import deque
from logging import getLogger
from typing import Literal

from .base import (
    CoverSequence,
    Directive,
    EvaluationResult,
    IrContainer,
    PlaceholderNode,
    PropertyDirective,
    PropertyIrNode,
    RawSExpr,
    RawSExprList,
    TriggerSequence,
)
from .primitives.automata_primitives import *
from .primitives.bool_primitives import And, Constant, Ite, Not, Or, RegGclk
from .primitives.clocked_primitives import (
    ClkPropOmega,
    ClkPropProp,
    ClkSeqAut,
    ClkSeqSeq,
)
from .primitives.simple_primitives import *
from .rewriting import (
    RewriteDict,
    RewriteRule,
    apply_rules,
    construct_rewritten_container,
    construct_rewritten_container_process_node,
)
from .semantic_evaluation.evaluate_automaton import (
    FiniteMemoDict,
    OmegaMemoDict,
    evaluate_finite_automaton,
    evaluate_omega_automaton,
)
from .semantic_evaluation.evaluate_simple import (
    BoolMemoDict,
    FencepostPosition,
    MaybeBool,
    Trace,
)

logger = getLogger(__name__)


#------------------------------------+
# PREPARE FOR AUTOMATON TRANSLATION  |
#------------------------------------+


def get_split_seq_repeat_rewrite_rule(container: IrContainer, node_id: NodeId) -> RewriteRule:
    """Get the rewrite rule to break seq-repeat primitives up into a concatenation
    of two seq-repeat primitives."""

    node: PropertyIrNode = container[node_id]

    if not isinstance(node, SeqRepeat):
        raise TypeError(f'Cannot generate seq-repeat rewrite rule for node {node} with wrong node type')

    repeat_range: Range = node.child1

    lower_bound: int = repeat_range.lower_bound
    upper_bound: int | Literal['$'] = repeat_range.upper_bound.value

    if lower_bound == 1 or lower_bound == upper_bound:
        return ([], []) # nothing to do

    if type(upper_bound) is int:
        rhs: RawSExprList = ['seq-concat',
            ['seq-repeat', ['range', str(lower_bound - 1), str(lower_bound - 1)], '<seq>'],
            ['seq-repeat', ['range', '1', str(upper_bound - lower_bound + 1)], '<seq>']]
    else:
        rhs: RawSExprList = ['seq-concat',
            ['seq-repeat', ['range', str(lower_bound - 1), str(lower_bound - 1)], '<seq>'],
            ['seq-repeat', ['range', '1', '$'], '<seq>']]

    return (['seq-repeat', '<range>', '<seq>'], rhs)


def prepare_container_for_automaton_translation(container: IrContainer):
    """Prepare container for simple property to automaton transformation.
    Breaks seq-repeat primitives up into a concatenation of two seq-repeat
    primitives as a preparation for the simple_to_automaton pass.
    Rewrite in-place in the input_container."""

    rewrite_dict: RewriteDict = {
        SeqRepeat: get_split_seq_repeat_rewrite_rule,
        #PropWeakBool: (['prop-weak-bool', '<bool>'],
        #    ['prop-weak', ['seq-bool', '<bool>']]),
        #PropStrongBool: (['prop-weak-bool', '<bool>'],
        #    ['prop-strong', ['seq-bool', '<bool>']])
    }

    apply_rules(container, rewrite_dict)


#-------------------------------+
# SIMPLE PROPERTY TO AUTOMATON  |
#-------------------------------+


def get_seq_repeat_to_aut_rewrite_rule(container: IrContainer, node_id: NodeId) -> RewriteRule:
    """Get the rewrite rule for the seq-repeat primitive with node_id to transform it
    into an automaton. For this, seq-repeat primitives must have been preprocessed
    with prepare_container_for_automaton_translation."""

    # NOTE both could be done in one step to improve efficiency by directly constructing
    # the automaton rule for the split seq-repeat

    node: PropertyIrNode = container[node_id]

    if not isinstance(node, SeqRepeat):
        raise TypeError(f'Cannot generate seq-repeat to aut-repeat rewrite rule for node {node} with wrong node type')

    repeat_range: Range = node.child1

    lower_bound: int = repeat_range.lower_bound
    upper_bound: int | Literal['$'] = repeat_range.upper_bound.value

    if lower_bound == upper_bound:
        rhs: RawSExprList = ['aut-repeat', str(upper_bound), '<seq>']

    elif lower_bound == 1 and type(upper_bound) is int:
        rhs: RawSExprList = ['aut-repeat-up-to', str(upper_bound), '<seq>']

    elif lower_bound == 1 and upper_bound == '$':
        rhs: RawSExprList = ['let-rec',
            ['start',
                ['aut-call-ex', '<seq>',
                    ['aut-or',
                        ['aut-acc', ['aut-false']],
                        ['aut-consume', ['true'], 'start', ['aut-false']]]]],
            'start']

    else:
        raise ValueError(f'Cannot generate seq-repeat to aut-repeat rewrite rule for node {node} that has not been split up')

    return (['seq-repeat', '<range>', '<seq>'], rhs)


def get_seq_concat_rewrite_rule(container: IrContainer, node_id: NodeId) -> RewriteRule:
    """Get the automaton translation rewrite rule for seq-concat, which can have
    any non-zero number of children."""

    # version with 2 children
    # SeqConcat: (['seq-concat', '<seq1>', '<seq2>'],
    #    ['aut-call-ex', '<seq1>', ['aut-consume', ['true'], '<seq2>', ['aut-false']]]),

    node: PropertyIrNode = container[node_id]

    if not isinstance(node, SeqConcat):
        raise TypeError(f'Cannot generate seq-concat rewrite rule for node {node} with wrong node type')

    children: list[NodeId] = node.children
    children_identifiers: list[str] = ['seq' + str(i) for i in range(len(children))]

    lhs: RawSExpr = ['seq-concat']
    lhs += children_identifiers

    return (lhs, seq_concat_rule_rhs(children_identifiers))

def seq_concat_rule_rhs(children_identifiers: list[str]) -> RawSExpr:
    """Construct the RHS of the automaton translation rewrite rule for seq-concat."""

    if len(children_identifiers) == 0:
        raise ValueError('Cannot construct rewrite rule for seq-concat with empty list of arguments.')
    elif len(children_identifiers) == 1:
        return children_identifiers[0]
    else:
        return ['aut-call-ex', children_identifiers[0], ['aut-consume', ['true'], seq_concat_rule_rhs(children_identifiers[1:]), ['aut-false']]]


def get_seq_fusion_rewrite_rule(container: IrContainer, node_id: NodeId) -> RewriteRule:
    """Get the automaton translation rewrite rule for seq-fusion, which can have
    any non-zero number of children."""

    # version with 2 children
    # SeqFusion: (['seq-fusion', '<seq1>', '<seq2>'],
    #    ['aut-call-ex', '<seq1>', '<seq2>']),

    node: PropertyIrNode = container[node_id]

    if not isinstance(node, SeqFusion):
        raise TypeError(f'Cannot generate seq-fusion rewrite rule for node {node} with wrong node type')

    children: list[NodeId] = node.children
    children_identifiers: list[str] = ['clk_seq' + str(i) for i in range(len(children))]

    lhs: RawSExpr = ['seq-fusion']
    lhs += children_identifiers

    return (lhs, seq_fusion_rule_rhs(children_identifiers))

def seq_fusion_rule_rhs(children_identifiers: list[str]) -> RawSExpr:
    """Construct the RHS of the automaton translation rewrite rule for seq-fusion."""

    if len(children_identifiers) == 0:
        raise ValueError('Cannot construct rewrite rule for seq-fusion with empty list of arguments.')
    elif len(children_identifiers) == 1:
        return children_identifiers[0]
    else:
        return ['aut-call-ex', children_identifiers[0], seq_fusion_rule_rhs(children_identifiers[1:])]


def simple_to_automaton(input_container: IrContainer) -> IrContainer:
    """Converts the simple properties/sequence in the container into their
    automata counterparts finite automata and omega automata.
    For this, the negation normal form (nnf) must have been established and
    seq-repeat and prop-weak-bool/prop-strong-bool primitives must have been
    preprocessed with prepare_container_for_automaton_transformation."""

    rewrite_rules: RewriteDict = {

        # SEQUENCE PRIMITIVES

        SeqBool: (['seq-bool', '<bool>'],
            ['aut-read', '<bool>', ['aut-acc', ['aut-false']], ['aut-false']]),

        SeqConcat: get_seq_concat_rewrite_rule,
        SeqFusion: get_seq_fusion_rewrite_rule,
        SeqRepeat: get_seq_repeat_to_aut_rewrite_rule,

        SeqOr: (['seq-or', '<seq_list>'],
            ['aut-or', '<seq_list>']),
        SeqIntersect: (['seq-intersect', '<seq_list>'],
            ['aut-call-ex', ['aut-and', '<seq_list>'], ['aut-acc', ['aut-false']]]),
        SeqFirstMatch: (['seq-first-match', '<seq>'],
            ['aut-call-first', '<seq>', ['aut-acc', ['aut-false']]]),

        # NOTE
        # it might make sense to change the prop-refuted primitive into seq-refuted
        # and wrap it into prop-strong in the nnf rewriting

        # aut-refuted applies an automaton transformaton that happens later
        PropRefuted: (['prop-refuted', '<seq>'],
            ['omega-call-ex-strong', ['aut-refuted', '<seq>'], ['omega-true']]),

        SeqNoMatch: (['seq-no-match'], ['aut-false']),

        # PROPERTY PRIMITIVES

        PropStrong: (['prop-strong', '<seq>'],
            ['omega-call-ex-strong', '<seq>', ['omega-true']]),
        PropWeak: (['prop-weak', '<seq>'],
            ['omega-call-ex-weak', '<seq>', ['omega-true']]),

        PropStrongBool: (['prop-strong-bool', '<bool>'],
            ['omega-strong-read', '<bool>', ['omega-true'], ['omega-false']]),
        PropWeakBool: (['prop-weak-bool', '<bool>'],
            ['omega-weak-read', '<bool>', ['omega-true'], ['omega-false']]),

        PropAnd: (['prop-and', '<prop_list>'],
            ['omega-and', '<prop_list>']),
        PropOr: (['prop-or', '<prop_list>'],
            ['omega-or', '<prop_list>']),

        # prop-nexttime and prop-strong-nexttime are already unrolled at this point
        PropNexttime: (['prop-nexttime', '<int=1>', '<prop>'],
            ['omega-weak-consume', ['true'], '<prop>', ['omega-false']]),
        PropStrongNexttime: (['prop-strong-nexttime', '<int=1>', '<prop>'],
            ['omega-strong-consume', ['true'], '<prop>', ['omega-false']]),

        PropOverlappedImplication: (['prop-overlapped-implication', '<seq>', '<prop>'],
            ['omega-call-all', '<seq>', '<prop>']),
        PropOverlappedFollowedBy: (['prop-overlapped-followed-by', '<seq>', '<prop>'],
            ['omega-call-ex-strong', '<seq>', '<prop>']),

        PropUntil: (['prop-until', '<prop1>', '<prop2>'],
            ['let-rec',
                ['start',
                    ['omega-or', ['omega-weak-read', ['false'], ['omega-true'], ['omega-false']],
                        '<prop2>',
                        ['omega-and', '<prop1>',
                            ['omega-weak-consume-acc', ['true'], 'start', ['omega-false']]]]],
                'start']),
        PropStrongUntilWith: (['prop-strong-until-with', '<prop1>', '<prop2>'],
            ['let-rec',
                ['start',
                    ['omega-and',
                        ['omega-strong-read', ['true'], ['omega-true'], ['omega-false']],
                        '<prop1>',
                        ['omega-or',
                            '<prop2>',
                            ['omega-strong-consume', ['true'], 'start', ['omega-false']]]]],
                'start']),

        # prop-reject-on/prop-accept-on apply automaton transformatons that happen later
        PropAcceptOn: (['prop-accept-on', '<bool>', '<prop>'],
            ['omega-accept-on', '<bool>', '<prop>']),
        PropRejectOn: (['prop-reject-on', '<bool>', '<prop>'],
            ['omega-reject-on', '<bool>', '<prop>']),

        PropFalse: (['prop-false'], ['omega-false']),
        PropTrue: (['prop-true'], ['omega-true']),

        # remove outermost type conversion primitives
        ClkSeqSeq: (['clk-seq-seq', '<seq>'], '<seq>'),
        ClkPropProp: (['clk-prop-prop', '<prop>'], '<prop>'),

    }

    output_container: IrContainer = construct_rewritten_container(input_container, rewrite_rules, type_classes_to_copy = [Bool, FiniteAutomaton, OmegaAutomaton])

    return output_container


#------------------+
# SUBCALL REMOVAL  |
#------------------+


def remove_single_subcall(node_id: NodeId, container: IrContainer):
    """Rewrites a subcall primitive.
    The subcall automaton must be an NFA, and must not contain any aut-refuted,
    aut-repeat, aut-repeat-up-to, or subcall primitives.
    In the case of aut-call-first, the subcall automnaton must be a DFA.
    In the case of omega-call-all, this transformation entails converting the
    subcall automaton into its dual UFA (universal finite automaton) by
    exchanging or/and and true/false."""

    node: PropertyIrNode = container[node_id]

    if isinstance(node, OmegaCallAll):

        rules: RewriteDict = {
            AutOr: (['aut-or', '<aut_list>'], ['omega-and', '<aut_list>']),
            AutFalse: (['aut-false'], ['omega-true']),
            AutTrue: (['aut-true'], ['omega-false']),
            AutConsume: (['aut-consume', '<bool>', '<aut1>', '<aut2>'], ['omega-weak-consume-acc', '<bool>', '<aut1>', '<aut2>']),
            AutRead: (['aut-read', '<bool>', '<aut1>', '<aut2>'], ['omega-weak-read', '<bool>', '<aut1>', '<aut2>']),
            AutAcc: get_aut_acc_rule_omega_call_all
        }

    elif isinstance(node, (OmegaCallExStrong, OmegaCallExWeak)):

        rules: RewriteDict = {
            AutOr: (['aut-or', '<aut_list>'], ['omega-or', '<aut_list>']),
            AutFalse: (['aut-false'], ['omega-false']),
            AutTrue: (['aut-true'], ['omega-true']),
            AutAcc: get_aut_acc_rule_omega_call_ex
        }

        if isinstance(node, OmegaCallExWeak):
            rules[AutConsume] = (['aut-consume', '<bool>', '<aut1>', '<aut2>'], ['omega-weak-consume', '<bool>', '<aut1>', '<aut2>'])
            rules[AutRead] = (['aut-read', '<bool>', '<aut1>', '<aut2>'], ['omega-weak-read', '<bool>', '<aut1>', '<aut2>'])

        elif isinstance(node, OmegaCallExStrong):
            rules[AutConsume] = (['aut-consume', '<bool>', '<aut1>', '<aut2>'], ['omega-strong-consume', '<bool>', '<aut1>', '<aut2>'])
            rules[AutRead] = (['aut-read', '<bool>', '<aut1>', '<aut2>'], ['omega-strong-read', '<bool>', '<aut1>', '<aut2>'])

    elif isinstance(node, (AutCallEx, AutCallFirst)):

        rules: RewriteDict = {
            AutFalse: (['aut-false'], ['aut-false']),
            AutTrue: (['aut-true'], ['aut-true']),
            AutConsume: (['aut-consume', '<bool>', '<aut1>', '<aut2>'], ['aut-consume', '<bool>', '<aut1>', '<aut2>']),
            AutRead: (['aut-read', '<bool>', '<aut1>', '<aut2>'], ['aut-read', '<bool>', '<aut1>', '<aut2>']),
        }

        if isinstance(node, AutCallEx):
            rules[AutAcc] = get_aut_acc_rule_aut_call_ex
            rules[AutOr] = (['aut-or', '<aut_list>'], ['aut-or', '<aut_list>'])
        elif isinstance(node, AutCallFirst):
            # there is no rule for aut-or because the automaton needs to be determinized first
            rules[AutAcc] = (['aut-acc', '<aut>'], '<successor>')

    else:
        raise ValueError('Cannot remove subcall at node %s', node)

    subcall_initial_state: NodeId = node.child1
    successor_initial_state: NodeId = node.child2

    # successor automaton initial state is given to rewriting method
    # to be usable inside the rewriting rule for aut-acc
    designated_nodes: dict[str, NodeId] = {'<successor>': successor_initial_state}

    # add signal nodes to corresponding_nodes
    corresponding_nodes: dict[NodeId, NodeId] = {}

    for signal_id in container.source_nodes.values():
        signal_repr_id = container.merged_nodes.find(signal_id)
        corresponding_nodes[signal_repr_id] = signal_repr_id

    logger.debug('Designated nodes: %s', designated_nodes)
    # apply rewriting rules
    root_node_id: NodeId = construct_rewritten_container_process_node(
        subcall_initial_state, container, container, rules, corresponding_nodes, [Bool], designated_nodes)
    root_node = container[root_node_id]

    # replace subcall node in container by root of the rewritten subcall automaton
    # for this, add new placeholder that has the node_id of the node to replace
    # then instantiate/merge this new placeholder with root of the rewritten subcall automaton
    # (no references need to be rewritten this way)
    if isinstance(node, (OmegaCallAll, OmegaCallExStrong, OmegaCallExWeak)):
        expected_type: type[PropertyIrNode] = OmegaAutomaton
    else:
        expected_type: type[PropertyIrNode] = FiniteAutomaton
    node_id_repr: NodeId = node.node_id
    new_placeholder_node: PropertyIrNode = PlaceholderNode(ir_container=container, node_id=node_id_repr, expected_type=expected_type)
    container.nodes[node_id_repr] = new_placeholder_node
    new_placeholder_node.instantiate_placeholder(root_node)


def get_aut_acc_rule_omega_call_all(container: IrContainer, node_id: NodeId) -> RewriteRule:
    """Rewriting rule for aut-acc when removing omega-call-all.
    It is rewritten to omega-and of the successor state and the successor
    automaton initial state. Simplify if the successor state of aut-acc is a sink.
    Because part of the removal of omega-call-all is the transformation from NFA
    to dual UFA, note that the polarity of aut-true and aut-false changes."""

    node: PropertyIrNode = container[node_id]
    assert(isinstance(node, AutAcc))

    child_node_id: NodeId = node.child
    child_node = container[child_node_id]

    # switched because true/false need be be inverted for the dual UFA
    if isinstance(child_node, AutTrue):
        return (['aut-acc', '<aut>'], ['omega-false'])
    elif isinstance(child_node, AutFalse):
        return (['aut-acc', '<aut>'], '<successor>')

    return (['aut-acc', '<aut>'], ['omega-and', '<aut>', '<successor>'])


def get_aut_acc_rule_omega_call_ex(container: IrContainer, node_id: NodeId) -> RewriteRule:
    """Rewriting rule for aut-acc when removing omega-call-ex-weak or omega-call-ex-strong.
    It is rewritten to omega-or of the successor state and the successor
    automaton initial state. Simplify if the successor state of aut-acc is a sink."""

    node: PropertyIrNode = container[node_id]
    assert(isinstance(node, AutAcc))

    child_node_id: NodeId = node.child
    child_node = container[child_node_id]

    if isinstance(child_node, AutTrue):
        return (['aut-acc', '<aut>'], ['omega-true'])
    elif isinstance(child_node, AutFalse):
        return (['aut-acc', '<aut>'], '<successor>')

    return (['aut-acc', '<aut>'], ['omega-or', '<aut>', '<successor>'])


def get_aut_acc_rule_aut_call_ex(container: IrContainer, node_id: NodeId) -> RewriteRule:
    """Rewriting rule for aut-acc when removing aut-call-ex.
    It is rewritten to omega-or of the successor state and the successor
    automaton initial state. Simplify if the successor state of aut-acc is a sink."""

    node: PropertyIrNode = container[node_id]
    assert(isinstance(node, AutAcc))

    child_node_id: NodeId = node.child
    child_node = container[child_node_id]

    if isinstance(child_node, AutTrue):
        return (['aut-acc', '<aut>'], '<aut>')
    elif isinstance(child_node, AutFalse):
        return (['aut-acc', '<aut>'], '<successor>')

    return (['aut-acc', '<aut>'], ['aut-or', '<aut>', '<successor>'])


def topological_order_of_subcalls(node_id: NodeId, container: IrContainer, encountered_nodes: set[NodeId]) -> list[NodeId]:
    """Determine the topological order of subcall nodes starting from node_id.
    For this, perform a DFS through the graph and add a subcall node to the
    order after its child nodes have been processed."""

    order: list[NodeId] = []

    current_node: PropertyIrNode = container[node_id]
    current_id_repr: NodeId = container.merged_nodes.find(node_id)
    encountered_nodes.add(current_id_repr)

    child_ids: list[NodeId] = current_node.get_child_ids()

    for child_id in child_ids:
        child_repr = container.merged_nodes.find(child_id)
        if child_repr not in encountered_nodes:
            encountered_nodes.add(child_repr)
            child_order = topological_order_of_subcalls(child_repr, container, encountered_nodes)
            order += child_order

    if isinstance(current_node, (OmegaCallExStrong, OmegaCallExWeak, OmegaCallAll, AutCallEx, AutCallFirst)):
        order.append(current_id_repr)

    return order


def remove_all_subcalls(container: IrContainer):
    """Rewrite all subcall primitives in the given container.
    For this determine the topological order of subcall nodes per sink nodes."""

    for sink_node_id in container.get_sink_nodes():

        nodes_to_rewrite = topological_order_of_subcalls(sink_node_id, container, set())

        logger.debug('sink_node: %s', sink_node_id)
        logger.debug('nodes_to_rewrite: %s', nodes_to_rewrite)
        for subcall_id in nodes_to_rewrite:
            logger.debug('Subcall removal subcall_id %s', subcall_id)
            remove_single_subcall(subcall_id, container)



#---------------------------+
# UNROLL REPEAT PRIMITIVES  |
#---------------------------+


def get_aut_repeat_rewrite_rule(container: IrContainer, node_id: NodeId) -> RewriteRule:
    """Get the rewrite rule for unrolling an aut-repeat primitive.
    The int parameter must be greater or equal to 1. """

    node: PropertyIrNode = container[node_id]
    assert(isinstance(node, AutRepeat))
    num: int = node.child1
    return (['aut-repeat', '<int>', '<aut>'], unrolled_aut_repeat_rhs(num))


def unrolled_aut_repeat_rhs(num: int) -> RawSExprList:
    """Get the RHS of a rewrite rule for unrolling an aut-repeat primitive.
    The int parameter must be greater or equal to 1. """

    if num == 1:
        return ['aut-call-ex', '<aut>', ['aut-acc', ['aut-false']]]
    elif num >= 2:
        return ['aut-call-ex', '<aut>',
            ['aut-consume', ['true'], unrolled_aut_repeat_rhs(num-1), ['aut-false']]]
    else:
        raise ValueError('Encountered aut-repeat primitive with int parameter < 1')


def get_aut_repeat_up_to_rewrite_rule(container: IrContainer, node_id: NodeId) -> RewriteRule:
    """Get the rewrite rule for unrolling an aut-repeat-up-to primitive.
    The int parameter must be greater or equal to 1. """

    node: PropertyIrNode = container[node_id]
    assert(isinstance(node, AutRepeatUpTo))
    num: int = node.child1
    return (['aut-repeat-up-to', '<int>', '<aut>'], unrolled_aut_repeat_up_to_rhs(num))


def unrolled_aut_repeat_up_to_rhs(num: int) -> RawSExprList:
    """Get the RHS of a rewrite rule for unrolling an aut-repeat-up-to primitive.
    The int parameter must be greater or equal to 1. """

    if num == 1:
        return ['aut-call-ex', '<aut>', ['aut-acc', ['aut-false']]]
    elif num >= 2:
        return ['aut-call-ex', '<aut>',
            ['aut-or', ['aut-acc', ['aut-false']],
                ['aut-consume', ['true'], unrolled_aut_repeat_up_to_rhs(num-1), ['aut-false']]]]
    else:
        raise ValueError('Encountered aut-repeat-up-to primitive with int parameter < 1')


def unroll_aut_repeat_primitives(container: IrContainer):
    """Rewrite all aut-repeat and aut-repeat-up-to primitive instances in the
    container by unrolling them in-place."""

    rules: RewriteDict = {
        AutRepeat: get_aut_repeat_rewrite_rule,
        AutRepeatUpTo: get_aut_repeat_up_to_rewrite_rule
    }

    apply_rules(container, rules)




#----------------------+
# COMPUTE OUTPUT BITS  |
#----------------------+



def compute_output_bits_omega(container: IrContainer):
    """For each omega-state of the automaton, compute whether the property
    holds, holds strongly, fails, or is pending, if the input trace ends in that
    state. The input must be an ABA, but omega-accept-on and omega-reject-on
    primitives are allowed.
    For this, use semantic evaluation to compute the results with different
    suffixes."""

    # weak satisfaction: suffix top_omega
    trace_weak: Trace = Trace((),  'top_omega')
    # neutral satisfaction: suffix end
    trace_neutral: Trace = Trace((),  'end')
    # strong satisfaction: suffix bot_omega
    trace_strong: Trace = Trace((),  'bot_omega')

    evaluation_results: dict[NodeId, EvaluationResult] = {}

    # fails: not weak satisfaction
    # pending: weak satisfaction & not neutral satisfaction
    # holds: neutral satisfaction & not strong satisfaction
    # holds strongly: strong satisfaction

    bool_results: BoolMemoDict = {}
    finite_results: FiniteMemoDict = {}
    omega_results: OmegaMemoDict = {}

    nodes_to_process: deque[NodeId] = deque(container.get_sink_nodes())
    explored_nodes: set[NodeId] = set()

    # perform DFS through the automaton
    while len(nodes_to_process) > 0:

        current_id: NodeId = nodes_to_process.popleft()
        current_repr: NodeId = container.merged_nodes.find(current_id)
        current_node: PropertyIrNode = container[current_repr]

        if isinstance(current_node, ClkPropOmega):
            child_repr: NodeId = container.merged_nodes.find(current_node.child)
            if child_repr not in explored_nodes:
                nodes_to_process.appendleft(child_repr)
                explored_nodes.add(child_repr)
            continue
        elif current_repr in evaluation_results or not isinstance(current_node, OmegaAutomaton):
            continue

        explored_nodes.add(current_repr)

        for child_id in current_node.get_child_ids():
            child_repr: NodeId = container.merged_nodes.find(child_id)
            if child_repr not in explored_nodes and isinstance(container[child_repr], OmegaAutomaton):
                nodes_to_process.appendleft(child_repr)
                explored_nodes.add(child_repr)

        # compute evaluation results
        weak_result: MaybeBool = evaluate_omega_automaton(
            current_repr, container, trace_weak, FencepostPosition('within_infinite_suffix'),
            frozenset(), bool_results, finite_results, omega_results)

        if weak_result == False:
            evaluation_results[current_repr] = EvaluationResult.FAILS
        elif weak_result == True:

            neutral_result: MaybeBool = evaluate_omega_automaton(
                current_repr, container, trace_neutral, FencepostPosition('within_infinite_suffix'),
                frozenset(), bool_results, finite_results, omega_results)

            if neutral_result == False:
                evaluation_results[current_repr] = EvaluationResult.PENDING
            elif neutral_result == True:

                strong_result: MaybeBool = evaluate_omega_automaton(
                    current_repr, container, trace_strong, FencepostPosition('within_infinite_suffix'),
                    frozenset(), bool_results, finite_results, omega_results)

                if strong_result == False:
                    evaluation_results[current_repr] = EvaluationResult.HOLDS
                elif strong_result == True:
                    evaluation_results[current_repr] = EvaluationResult.HOLDS_STRONGLY

        if current_repr not in evaluation_results:
            raise RuntimeError('Failed to compute output bits for node %s', current_node)

    container.evaluation_results = evaluation_results
    return evaluation_results



#----------------------+
# SINK NORMALIZATION   |
#----------------------+


def find_false_sinks_aut(container: IrContainer):
    """Identify finite automaton states that cannot lead to a match in the
    future (using the top-symbol).
    The input must be an ABA/AFA, but omega-accept-on and omega-reject-on
    primitives are allowed."""

    trace_weak: Trace = Trace((),  'top_omega')

    impossible_match_ids: set[NodeId] = set()

    bool_results: BoolMemoDict = {}
    finite_results: FiniteMemoDict = {}

    nodes_to_process: deque[NodeId] = deque(container.get_sink_nodes())
    queued_nodes: set[NodeId] = set()
    finished_nodes: set[NodeId] = set()

    while len(nodes_to_process) > 0:

        current_id: NodeId = nodes_to_process.popleft()
        current_repr: NodeId = container.merged_nodes.find(current_id)
        current_node: PropertyIrNode = container[current_repr]

        if isinstance(current_node, ClkSeqAut):
            child_repr: NodeId = container.merged_nodes.find(current_node.child)
            if child_repr not in queued_nodes:
                nodes_to_process.appendleft(child_repr)
                queued_nodes.add(child_repr)
            continue
        elif current_repr in finished_nodes or not isinstance(container[current_repr], FiniteAutomaton):
            continue

        queued_nodes.add(current_repr)

        for child_id in container[current_repr].get_child_ids():
            child_repr: NodeId = container.merged_nodes.find(child_id)
            if child_repr not in queued_nodes and isinstance(container[child_repr], FiniteAutomaton):
                nodes_to_process.appendleft(child_repr)
                queued_nodes.add(child_repr)

        # compute evaluation results
        matches: list[FencepostPosition] = evaluate_finite_automaton(
            current_repr, container, trace_weak, FencepostPosition(('at', 0)), bool_results, finite_results)

        if len(matches) == 0:
            impossible_match_ids.add(current_repr)

        finished_nodes.add(current_repr)

    return impossible_match_ids


def sink_normalization(container: IrContainer):
    """Identify states that are equivalent to true/false-sinks, and replace them
    in-place by omega-true/false or aut-false. The primitive aut-true should not
    occur in the container, because it never gets constructed.
    The input must be an ABA/AFA, but omega-accept-on and omega-reject-on
    primitives are allowed."""

    if container.evaluation_results is None:
        omega_eval_results: dict[NodeId, EvaluationResult] = compute_output_bits_omega(container)
    else:
        omega_eval_results: dict[NodeId, EvaluationResult] = container.evaluation_results
    impossible_match_ids: set[NodeId] = find_false_sinks_aut(container)

    nodes_to_process: deque[NodeId] = deque(container.get_sink_nodes())
    queued_nodes: set[NodeId] = set()
    finished_nodes: set[NodeId] = set()

    while len(nodes_to_process) > 0:

        current_id: NodeId = nodes_to_process.popleft()
        current_repr: NodeId = container.merged_nodes.find(current_id)
        current_node: PropertyIrNode = container[current_repr]

        if isinstance(current_node, (ClkSeqAut, ClkPropOmega)):
            child_repr: NodeId = container.merged_nodes.find(current_node.child)
            if child_repr not in queued_nodes:
                nodes_to_process.appendleft(child_repr)
                queued_nodes.add(child_repr)
            continue
        elif current_repr in finished_nodes or not isinstance(current_node, (FiniteAutomaton, OmegaAutomaton)):
            continue

        queued_nodes.add(current_repr)
        finished_nodes.add(current_repr)

        if isinstance(current_node, OmegaAutomaton):
            if omega_eval_results[current_repr] == EvaluationResult.FAILS and not isinstance(current_node, OmegaFalse):
                new_node: PropertyIrNode = container.add_node_by_kwargs(OmegaFalse, {})
                container.replace_node_id_by_node(current_repr, new_node)
                # this also updates container.evaluation_results
                omega_eval_results[new_node.node_id] = EvaluationResult.FAILS
                continue
            elif omega_eval_results[current_repr] == EvaluationResult.HOLDS_STRONGLY and not isinstance(current_node, OmegaTrue):
                new_node: PropertyIrNode = container.add_node_by_kwargs(OmegaTrue, {})
                container.replace_node_id_by_node(current_repr, new_node)
                omega_eval_results[new_node.node_id] = EvaluationResult.HOLDS_STRONGLY
                continue
        elif isinstance(current_node, FiniteAutomaton):
            if current_repr in impossible_match_ids and not isinstance(current_node, AutFalse):
                new_node: PropertyIrNode = container.add_node_by_kwargs(AutFalse, {})
                container.replace_node_id_by_node(current_repr, new_node)
                continue

        for child_id in current_node.get_child_ids():
            child_repr: NodeId = container.merged_nodes.find(child_id)
            if child_repr not in queued_nodes and isinstance(container[child_repr], (FiniteAutomaton, OmegaAutomaton)):
                nodes_to_process.appendleft(child_repr)
                queued_nodes.add(child_repr)



#-----------------------------------+
# PREPARE FOR CIRCUIT CONSTRUCTION  |
#-----------------------------------+


CONSUME_TYPES = (OmegaWeakConsume, OmegaWeakConsumeAcc, OmegaStrongConsume, OmegaStrongConsumeAcc, AutConsume)
READ_TYPES = (OmegaWeakRead, OmegaStrongRead, AutRead)
READ_CONSUME_TYPES = CONSUME_TYPES + READ_TYPES


def wrap_root_sink_in_or(container: IrContainer):
    """If an automaton root node in a directive is omega/aut-true/false
    (child of the obligatory type conversion node), it gets wrapped
    inside an omega/aut-or primtive whose successor is only the original root
    node. This enables the application of topological_order_one_step and
    compute_reachability_data."""

    for directive in container.directives:
        root_id: NodeId = directive.node_id
        root_node: PropertyIrNode = container[root_id]
        # cases where the root node is tyoe conversion node around true/false-sink (Directive is not RootTestDirective)
        if isinstance(root_node, ClkPropOmega):
            root_omega_id: NodeId = root_node.child
            root_omega_node: PropertyIrNode = container[root_omega_id]
            if isinstance(root_omega_node, (OmegaTrue, OmegaFalse)):
                new_node: PropertyIrNode = container.add_node_by_kwargs(OmegaOr, {'children': [root_omega_id]})
                root_node.child = new_node.node_id
        elif isinstance(root_node, ClkSeqAut):
            root_aut_id: NodeId = root_node.child
            root_aut_node: PropertyIrNode = container[root_aut_id]
            if isinstance(root_aut_node, (AutTrue, AutFalse)):
                new_node: PropertyIrNode = container.add_node_by_kwargs(AutOr, {'children': [root_aut_id]})
                root_node.child = new_node.node_id
        # cases where the root node itself is a true/false-sink (Directive is RootTestDirective)
        elif isinstance(root_node, (OmegaTrue, OmegaFalse)):
            new_node: PropertyIrNode = container.add_node_by_kwargs(OmegaOr, {'children': [root_id]})
            directive.node_id = new_node.node_id
        elif isinstance(root_node, (AutTrue, AutFalse)):
            new_node: PropertyIrNode = container.add_node_by_kwargs(AutOr, {'children': [root_id]})
            directive.node_id = new_node.node_id
        # non-automaton case
        elif not isinstance(root_node, (OmegaAutomaton, FiniteAutomaton)):
            logger.warning('Cannot wrap root node in or-primitive because it has non-automaton type')


def topological_order_one_step(
    node_id: NodeId,
    container: IrContainer,
    encountered_nodes: set[NodeId],
    call_stack: set[NodeId],
    only_child: bool | None = None) -> deque[NodeId]:
    """Starting from node_id, compute the topological order of states
    that are reachable from it within 1 time step, including the node itself.
    If only_child is set and the node_id belongs to a read/consume-node, only
    the descendents in the direction of the first (True) resp. second (False)
    successor of that node are explored.
    This is the order in which the reachability-condition bool is computed along
    the DAG-formed path between consume-states.
    For this, perform a DFS and add a node to the order after its child nodes
    have been added. If a sink-state or consume-state is encountered, do not
    explore its children.
    Checks if the successor of aut-acc is aut-false, and if cycles contain
    consume-states. If these conditions are violated, an Error is raised."""

    order: deque[NodeId] = deque()

    current_node: PropertyIrNode = container[node_id]
    current_id_repr: NodeId = container.merged_nodes.find(node_id)
    encountered_nodes.add(current_id_repr)

    assert isinstance(current_node, (AutConsume, AutRead, AutAcc, AutTrue, AutFalse, AutOr,
        OmegaOr, OmegaTrue, OmegaFalse, OmegaWeakRead, OmegaStrongRead,
        OmegaWeakConsume, OmegaStrongConsume, OmegaWeakConsumeAcc, OmegaStrongConsumeAcc))

    call_stack.add(current_id_repr)

    child_ids: list[NodeId] = current_node.get_child_ids()

    if only_child == True and isinstance(current_node, READ_CONSUME_TYPES):
        child_ids = [current_node.child2]
    elif only_child == False and isinstance(current_node, READ_CONSUME_TYPES):
        child_ids = [current_node.child3]

    for child_id in child_ids:
        child_repr: NodeId = container.merged_nodes.find(child_id)
        child_node: PropertyIrNode = container[child_repr]
        # check  for forbidden cycle
        if child_repr in call_stack and not isinstance(child_node, (Bool, AutConsume, AutTrue, AutFalse, OmegaTrue, OmegaFalse,
                OmegaWeakConsume, OmegaStrongConsume, OmegaWeakConsumeAcc, OmegaStrongConsumeAcc)):
            raise ValueError('Encountered cycle without progress in time at {current_node}')

        elif child_repr not in encountered_nodes:
            encountered_nodes.add(child_repr)
            if not isinstance(child_node, (Bool, AutAcc, AutConsume, AutTrue, AutFalse, OmegaTrue, OmegaFalse,
                OmegaWeakConsume, OmegaStrongConsume, OmegaWeakConsumeAcc, OmegaStrongConsumeAcc)):

                call_stack_copy: set[NodeId] = call_stack.copy()
                child_order: deque[NodeId] = topological_order_one_step(child_repr, container, encountered_nodes, call_stack_copy)
                child_order.reverse()
                order.extendleft(child_order)

            elif isinstance(child_node, AutAcc): # check for forbidden successor of aut-acc
                acc_child_id: NodeId = child_node.child
                acc_child: PropertyIrNode = container[acc_child_id]
                assert isinstance(acc_child, AutFalse), 'Encountered aut-acc with child {acc_child} other than aut-false'

    order.appendleft(current_id_repr)

    return order


type ReachabilityCondition = NodeId | Literal['no_condition']
NO_CONDITION: ReachabilityCondition = 'no_condition'


def combine_bools(
    container: IrContainer,
    lhs_stored: ReachabilityCondition,
    rhs_condition: NodeId | None,
    rhs_stored: ReachabilityCondition | None,
    polarity: bool = True) -> ReachabilityCondition:
    """Combine reachability conditions of two nodes that are connected by an
    edge. That reachability bool is the updated reachability bool of the target
    node (must be set outside of this method).
    - lhs_stored: computed reachability bool of the start node
    (it is assumed that this is existent and does not change anymore)
    - rhs_stored: computed reachability bool of the target node
    (None means there is no bool computed yet)
    - rhs_condition: bool condition in the target node
    (None means there is no condition - this applies to or-nodes.)"""

    logger.debug('combine_bools: %s %s %s %s', lhs_stored, rhs_condition, rhs_stored, polarity)

    # add negation to rhs_condition if used for second successor node
    rhs_condition_with_polarity: NodeId | None = None
    if rhs_condition is not None:
        if polarity:
            rhs_condition_with_polarity = rhs_condition
        else:
            new_node: PropertyIrNode = container.add_node_by_kwargs(Not, {'child': rhs_condition})
            rhs_condition_with_polarity = new_node.node_id

    # if the target node was already reached by some other path without condition
    # it stays without condition (because we take the disjunction across parallel paths)
    if rhs_stored == NO_CONDITION:
        assert rhs_condition is None
        return NO_CONDITION

    # if there is no condition to reach the output of the start node
    # take only the condition inside the target node
    # (even if there might be other paths to it with more conditions)
    if lhs_stored == NO_CONDITION:
        if rhs_condition_with_polarity is not None:
            return rhs_condition_with_polarity
        else:
            return NO_CONDITION

    # the lhs node has some stored condition
    elif isinstance(lhs_stored, NodeId):

        # conjunction of lhs_stored and rhs_condition
        # if there is no rhs_condition, treat lhs_stored like the conjunction
        if rhs_condition_with_polarity is not None:
            lhs_stored_node: PropertyIrNode = container[lhs_stored]
            if isinstance(lhs_stored_node, And):
                # if there is already a conjunction, create a new and-node combining children and new condition
                new_node: PropertyIrNode = container.add_node_by_kwargs(And, {'children': lhs_stored_node.children + [rhs_condition_with_polarity]})
            else:
                new_node: PropertyIrNode = container.add_node_by_kwargs(And, {'children': [lhs_stored, rhs_condition_with_polarity]})
            conjunction = new_node.node_id
        else:
            conjunction = lhs_stored

        if rhs_stored is None:

            if rhs_condition_with_polarity is not None:
                return conjunction
            else:
                return lhs_stored

        # disjunction of rhs_stored and (conjunction of lhs_stored and rhs_condition)
        elif isinstance(rhs_stored, NodeId):

            rhs_stored_node: PropertyIrNode = container[rhs_stored]

            # if there is already a disjunction, create a new or-node combining children and conjunction
            if isinstance(rhs_stored_node, Or):
                new_node: PropertyIrNode = container.add_node_by_kwargs(Or, {'children': rhs_stored_node.children + [conjunction]})
            else:
                new_node: PropertyIrNode = container.add_node_by_kwargs(Or, {'children': [rhs_stored, conjunction]})
            return new_node.node_id

    raise ValueError('Failed to combine reachability bools for input {lhs_stored} {rhs_condition} {rhs_stored} {false_output}')



type ReachabilityStart = tuple[NodeId, bool | Literal['initial']]
type ReachabilityDict = dict[tuple[NodeId, bool], ReachabilityCondition]
type ReachabilityData = dict[ReachabilityStart, ReachabilityDict]

@dataclass
class ExtendedReachabilityData:
    reachability_data: ReachabilityData
    false_nodes: set[ReachabilityStart]
    true_nodes: set[ReachabilityStart]
    acc_nodes: set[ReachabilityStart]
    processed_from_nodes: set[ReachabilityStart]


def add_condition_to_child(container: IrContainer,
    current_dict: ReachabilityDict,
    child_id: NodeId,
    lhs_stored: ReachabilityCondition,
    processed_from_nodes: set[ReachabilityStart],
    from_nodes_queue: deque[ReachabilityStart],
    false_nodes: set[ReachabilityStart],
    true_nodes: set[ReachabilityStart],
    acc_nodes: set[ReachabilityStart]):
    """Add a ReachabilityCondition to a given child node into the given
    ReachabilityDict. If the child should be a ReachabiltyStart itself and has
    not been processed yet, it is added to the from_nodes_queue."""

    child_node: PropertyIrNode = container[child_id]
    child_repr: NodeId = container.merged_nodes.find(child_id)

    rhs_stored_first: ReachabilityCondition | None = current_dict.get((child_repr, True))
    rhs_stored_second: ReachabilityCondition | None = current_dict.get((child_repr, False))

    if isinstance(child_node, READ_CONSUME_TYPES):
        current_dict[child_repr, True] = combine_bools(container, lhs_stored, child_node.child1, rhs_stored_first, True)
        current_dict[child_repr, False] = combine_bools(container, lhs_stored, child_node.child1, rhs_stored_second, False)

        # check whether child should be added to from_nodes_queue
        if isinstance(child_node, CONSUME_TYPES) and \
            (child_repr, True) not in processed_from_nodes and \
            (child_repr, True) not in from_nodes_queue:

            from_nodes_queue.append((child_repr, True))
            from_nodes_queue.append((child_repr, False))

    else:
        current_dict[child_repr, True] = combine_bools(container, lhs_stored, None, rhs_stored_first, True)

        if isinstance(child_node, (AutTrue, OmegaTrue)):
            true_nodes.add((child_repr, True))
        elif isinstance(child_node, (AutFalse, OmegaFalse)):
            false_nodes.add((child_repr, True))
        elif isinstance(child_node, AutAcc):
            acc_nodes.add((child_repr, True))



def compute_reachability_data(
        node_id: NodeId,
        container: IrContainer) -> ExtendedReachabilityData:
    """Starting from node_id as the initial state, compute for this initial
    state and for each consume-state the bool to get to the next consume-state
    or sink-state (aut/omega-true/false or aut-acc) reachable within 1 time step.
    This information is needed for the circuit construction.
    The input automaton must be an NFA/NBA. It should be sink-normalized.
    The successor of aut-acc must be aut-false, and there must not exist a cycle
    without consume-states."""

    repr_id: NodeId = container.merged_nodes.find(node_id)

    # from-nodes: initial state, consume-states
    # to-nodes: consume-states, omega-true/false, aut-acc (depending on automaton type)

    # the bool condition of a consume-state needs to be counted towards
    # the path leading to it, not the path leading from it
    # (because the check is part of the previous time step)

    # NOTE at the moment condition (true) is handled exactly like all other bools
    # special treatment to not add it to an existing condition?

    # from_node -> { (one_step_reachable_node, first_or_second_successor_or_before_node) -> bool_condition_node }
    reachability_data: ReachabilityData = {}

    from_nodes_queue: deque[ReachabilityStart] = deque([(repr_id, 'initial')])

    processed_from_nodes: set[ReachabilityStart] = set()

    # these sets of nodes are each treated in a uniform way later in the circuit construction
    false_nodes: set[ReachabilityStart] = set()
    true_nodes: set[ReachabilityStart] = set()
    acc_nodes: set[ReachabilityStart] = set()

    while from_nodes_queue:

        logger.debug('from_nodes_queue: %s', from_nodes_queue)

        (from_node_id, polarity) = from_nodes_queue.popleft()
        processed_from_nodes.add((from_node_id, polarity))

        # determine topological order of nodes reachable within 1 time step
        order: deque[NodeId] = topological_order_one_step(from_node_id, container, set(), set(), only_child=polarity if type(polarity) is bool else None)
        logger.debug('order: %s', order)

        # create dict for all reachability bools when starting from the current from-node
        current_dict: ReachabilityDict = {}
        reachability_data[from_node_id, polarity] = current_dict

        first_node: bool = True
        # for each node in topological order
        for reachable_id in order:
            reachable_node: PropertyIrNode = container[reachable_id]
            logger.debug('reachable_node: %s', reachable_node)

            if isinstance(reachable_node, (AutOr, OmegaOr)):

                if first_node:
                    lhs_stored: ReachabilityCondition = NO_CONDITION
                    # regardless of the contents of the first node, there is no condition at the beginning
                else:
                    lhs_stored: ReachabilityCondition = current_dict[(reachable_id, True)]
                    # every node except for the first in the topological order
                    # should already contain a reachability bool

                for child_id in reachable_node.get_child_ids():

                    add_condition_to_child(container, current_dict, child_id, lhs_stored, processed_from_nodes,\
                        from_nodes_queue, false_nodes, true_nodes, acc_nodes)


            elif isinstance(reachable_node, READ_CONSUME_TYPES):

                if first_node:
                    if polarity in [True, False]:
                        lhs_stored_first: ReachabilityCondition = NO_CONDITION
                        lhs_stored_second: ReachabilityCondition = NO_CONDITION
                    else: # initial node
                        lhs_stored_first: ReachabilityCondition = combine_bools(container, 'no_condition', reachable_node.child1, None, polarity=True)
                        current_dict[reachable_id, True] = lhs_stored_first
                        lhs_stored_second: ReachabilityCondition = combine_bools(container, 'no_condition', reachable_node.child1, None, polarity=False)
                        current_dict[reachable_id, False] = lhs_stored_second

                else:
                    lhs_stored_first: ReachabilityCondition = current_dict[reachable_id, True]
                    lhs_stored_second: ReachabilityCondition = current_dict[reachable_id, False]

                for child_id, child_polarity in [(reachable_node.child2, True), (reachable_node.child3, False)]:

                    if polarity != 'initial' and first_node and child_polarity != polarity:
                        continue

                    lhs_stored: ReachabilityCondition = lhs_stored_first if child_polarity else lhs_stored_second

                    logger.debug('lhs_stored: %s', lhs_stored)

                    add_condition_to_child(container, current_dict, child_id, lhs_stored, processed_from_nodes,\
                        from_nodes_queue, false_nodes, true_nodes, acc_nodes)

            else:
                raise ValueError('Encountered unexpected node {reachable_node} in topological order for {from_node}')

            first_node = False

    return ExtendedReachabilityData(reachability_data, false_nodes, true_nodes, acc_nodes, processed_from_nodes)



type SimpleReachabilityDict = dict[tuple[NodeId, bool] | Literal['true', 'false', 'acc'], ReachabilityCondition]
type SimpleReachabilityData = dict[ReachabilityStart, SimpleReachabilityDict]


def simplify_reachability_data(
    container: IrContainer,
    ext_reachability_data: ExtendedReachabilityData) -> SimpleReachabilityData:
    """Filter the reachability data to remove all non-essential nodes (that do
    not become registers) and simplify sinks and acceptable states, because
    those shall become a single state, respectively. For each from-node, there
    is a single boolean condition to reach a true/false-sink or aut-acc,
    respectively.
    Assume that the input automaton that the ext_reachability_data is based on
    is sink-normalized."""

    reachability_data: ReachabilityData = ext_reachability_data.reachability_data
    simplified_reachability_data: SimpleReachabilityData = {}

    processed_from_nodes: set[ReachabilityStart] = ext_reachability_data.processed_from_nodes

    # because we assume that the input automaton was sink-normalized
    # there are no nodes present that should actually be a true/false-sink

    false_nodes: set[ReachabilityStart] = ext_reachability_data.false_nodes
    true_nodes: set[ReachabilityStart] = ext_reachability_data.true_nodes
    acc_nodes: set[ReachabilityStart] = ext_reachability_data.acc_nodes

    end_nodes: set[ReachabilityStart] = set().union(false_nodes, true_nodes, acc_nodes)

    # remove all non-essential states from the dict
    # that is, all those entries where either start or target is non-essential
    # (essential = non-sink/acc-from-nodes and sink/acc-nodes)

    for from_node_repr, from_dict in reachability_data.items():

        simple_from_dict: SimpleReachabilityDict = {}
        simplified_reachability_data[from_node_repr] = simple_from_dict

        for to_node, polarity in from_dict:

            bool_condition: ReachabilityCondition = from_dict[to_node, polarity]

            if (to_node, polarity) in end_nodes:
                # combine all sinks and acc-nodes, respectively
                # also combine their reachability bools, respectively
                for (set_to_check, key_name) in [(false_nodes, 'false'), (true_nodes, 'true'), (acc_nodes, 'acc')]:
                    if (to_node, polarity) in set_to_check:
                        if key_name in simple_from_dict:
                            already_stored: ReachabilityCondition = simple_from_dict[key_name]
                            simple_from_dict[key_name] = combine_bools(container, bool_condition, None, already_stored, True)
                        else:
                            assert key_name == 'false' or key_name == 'true' or key_name ==  'acc'
                            simple_from_dict[key_name] = bool_condition

            elif (to_node, polarity) not in end_nodes and (to_node, polarity) in processed_from_nodes:
                simple_from_dict[to_node, polarity] = bool_condition

    return simplified_reachability_data


def construct_safety_checker_circuit(directive: Directive, container: IrContainer) -> NodeId:
    """Given a directive and the container holding it, construct its safety
    checker circuit. The directive must contain an automaton in the normal form
    required by compute_reachability_data. Returns the node id of the checker
    circuit output. For assertion-like directives, the output goes high if the
    property fails. For cover-sequence and trigger-sequence, it goes high on
    matches."""

    # TODO what should be the output for cover-property?

    dir_root_id: NodeId = directive.node_id
    dir_root_node: PropertyIrNode = container[dir_root_id]

    seq_mode: bool = False

    disable_iff: NodeId | None = None
    reset_iff: NodeId | None = None

    if isinstance(directive, PropertyDirective):

        assert isinstance(dir_root_node, (ClkPropOmega, ClkSeqAut))
        root_id: NodeId = dir_root_node.child
        disable_iff = directive.disable_iff
        reset_iff = directive.reset_iff
        assert(disable_iff is None or reset_iff is None)

        if isinstance(directive, (CoverSequence, TriggerSequence)):
            seq_mode = True

    else: # RootTestDirective

        assert isinstance(dir_root_node, (FiniteAutomaton, OmegaAutomaton, ClkPropOmega, ClkSeqAut))
        if isinstance(dir_root_node, (ClkPropOmega, ClkSeqAut)):
            root_id: NodeId = dir_root_node.child
        else:
            root_id = dir_root_id

        if isinstance(container[root_id], FiniteAutomaton):
            seq_mode = True

    ext_reach_data: ExtendedReachabilityData = compute_reachability_data(root_id, container)
    reach_data: SimpleReachabilityData = simplify_reachability_data(container, ext_reach_data)

    # create registers for each start node + 1 acc/true-sink
    # with or-primitive at input

    constant_true: PropertyIrNode = container.add_node_by_kwargs(Constant, {'value': True})
    constant_false: PropertyIrNode = container.add_node_by_kwargs(Constant, {'value': False})

    start_node_regs: dict[ReachabilityStart, PropertyIrNode] = {}
    start_node_ors: dict[ReachabilityStart, PropertyIrNode] = {}

    # disable-iff / reset-iff logic
    reset_condition: NodeId | None = None
    if reset_iff is not None:
        reset_condition = reset_iff
    elif disable_iff is not None:
        reset_or_node: PropertyIrNode = container.add_node_by_kwargs(Or, {'children': [disable_iff]})
        reset_reg_node: PropertyIrNode = container.add_node_by_kwargs(RegGclk, {'child': reset_or_node.node_id})
        reset_or_node.children.append(reset_reg_node.node_id)
        reset_condition = reset_or_node.node_id

    initial_node: ReachabilityStart | None = None
    for start_node in reach_data:

        if start_node[1] == 'initial':
            initial_value: NodeId = constant_true.node_id
            # the initial node has constant false input because it is not reachable by any node
            next_state_input_id: NodeId = constant_false.node_id
            initial_node = start_node
        else:
            initial_value: NodeId =  constant_false.node_id
            start_node_ors[start_node] = container.add_node_by_kwargs(Or, {'children': []})
            next_state_input_id: NodeId = start_node_ors[start_node].node_id

        if reset_condition is not None:
            ite_node: PropertyIrNode = container.add_node_by_kwargs(Ite,
                {'child1': reset_condition, 'child2': initial_value, 'child3': next_state_input_id})
            start_node_regs[start_node] = container.add_node_by_kwargs(RegGclk,
                {'child1': initial_value, 'child2': ite_node.node_id})
        else:
            start_node_regs[start_node] = container.add_node_by_kwargs(RegGclk,
                {'child1': initial_value, 'child2': next_state_input_id})

    assert initial_node is not None
    initial_reg: PropertyIrNode = start_node_regs[initial_node]

    # additional register for true-sink or acc
    true_acc_or: PropertyIrNode = container.add_node_by_kwargs(Or, {'children': []})
    true_acc_reg: PropertyIrNode = container.add_node_by_kwargs(RegGclk,
        {'child1': constant_false.node_id, 'child2': true_acc_or.node_id})
    if not seq_mode:
        # true-sink gets self-loop
        true_acc_or.children.append(true_acc_reg.node_id)

    # for each connection add condition to or-primitive input of target node
    for start_node, reach_dict in reach_data.items():
        start_reg_node_id: NodeId = start_node_regs[start_node].node_id
        for target_node, bool_condition in reach_dict.items():

            if target_node == 'false':
                continue
            elif target_node == 'true' or target_node == 'acc':
                target_or_node: PropertyIrNode = true_acc_or
            else:
                target_or_node: PropertyIrNode = start_node_ors[target_node]

            assert isinstance(target_or_node, Or)
            if bool_condition == 'no_condition':
                target_or_node.children.append(start_reg_node_id)

            else: # NodeId
                and_node: PropertyIrNode = container.add_node_by_kwargs(And, {'children': [start_reg_node_id, bool_condition]})
                target_or_node.children.append(and_node.node_id)

    # output logic
    if seq_mode:
        # output is only the input to the acc-register
        output_id: NodeId = true_acc_or.node_id
    else:
        # output is negated disjunction over all inputs to non-initial registers + initial register output (= 1 in initial cycle)
        disjunction_set: set[NodeId] = {node.node_id for node in start_node_ors.values()}
        #disjunction_set.add(initial_reg.node_id)
        disjunction_set.add(true_acc_or.node_id)
        output_or: PropertyIrNode = container.add_node_by_kwargs(Or, {'children': list(disjunction_set)})
        output_not_or: PropertyIrNode = container.add_node_by_kwargs(Not, {'child': output_or.node_id})
        output_id: NodeId = output_not_or.node_id

    container.node_names[container.uniquify('directive_output')] = output_id
    container.node_names[container.uniquify('true_acc_or')] = true_acc_or.node_id
    container.node_names[container.uniquify('initial_state')] = initial_reg.node_id

    return output_id
