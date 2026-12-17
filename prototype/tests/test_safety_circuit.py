from logging import getLogger
from pathlib import Path

from hypothesis import example, given, settings
from ir.automata import (
    construct_safety_checker_circuit,
    prepare_container_for_automaton_translation,
    remove_all_subcalls,
    simple_to_automaton,
    sink_normalization,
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
    Sequence,
)
from ir.parsing import parse_document, parse_raw_sexpr
from ir.primitives.bool_primitives import (
    ChangingGclk,
    Eq,
    FallingGclk,
    FutureGclk,
    Ite,
    RisingGclk,
    Xor,
)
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
from ir.semantic_evaluation.evaluate_simple import (
    BoolMemoDict,
    FencepostPosition,
    MaybeBool,
    PropertyMemoDict,
    SequenceMemoDict,
    Trace,
    evaluate_bool,
    evaluate_property,
    sequence_matches,
)

from tests.strategies import random_ir_with_trace_simple

logger = getLogger(__name__)


forbidden_primitives = (
            Xor, Ite, Eq, ChangingGclk, RisingGclk, FallingGclk, FutureGclk,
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


def check_circuit_random_property_evaluation(doc_and_trace: tuple[str, Trace], visualize=False):

    doc: str = doc_and_trace[0]
    trace: Trace = doc_and_trace[1]
    trace_top: Trace = Trace(trace.finite_part, 'top_omega')
    trace_end: Trace = Trace(trace.finite_part, 'end')

    bool_results1: BoolMemoDict = {}
    seq_results1: SequenceMemoDict = {}
    prop_results1: PropertyMemoDict = {}

    bool_results2: BoolMemoDict = {}

    input_container: IrContainer = IrContainer()
    parse_document(parse_raw_sexpr(doc), input_container)

    root_node_id: NodeId = input_container.get_sink_nodes()[0]
    root_node: PropertyIrNode = input_container[root_node_id]

    property_actual_bool: bool | None = None
    matches: frozenset[FencepostPosition] | None = None
    if isinstance(root_node, Property):
        property_weak_satisfaction: MaybeBool = evaluate_property(root_node_id, input_container,
            trace_top, FencepostPosition(('at', 0)), bool_results1, seq_results1, prop_results1)
        assert property_weak_satisfaction != 'unknown'
        property_actual_bool = property_weak_satisfaction in [True, 'top']

    else:
        matches = sequence_matches(
            root_node_id, input_container, trace_end, FencepostPosition(('at', 0)), bool_results1, seq_results1)

    prepare_container_for_automaton_translation(input_container)
    output_container: IrContainer = simple_to_automaton(input_container)

    unroll_aut_repeat_primitives(output_container)
    remove_all_subcalls(output_container)

    input_container.canonical_id_renaming(remove_unreachable_declared_nodes=True)
    output_container.canonical_id_renaming(remove_unreachable_declared_nodes=True)

    sink_normalization(output_container)
    wrap_root_sink_in_or(output_container)

    output_node_id: NodeId = construct_safety_checker_circuit(output_container.directives[0], output_container)

    if visualize:
        output_directory: Path = Path('./output')
        input_container.bypass_placeholders()
        output_container.bypass_placeholders()
        input_container.show_graph(output_directory / 'circuit_simple_property_input.png')
        output_container.show_graph(output_directory / 'circuit_output.png')

    if property_actual_bool is not None:
        circuit_result: MaybeBool = evaluate_bool(output_node_id, output_container,
            trace_top, FencepostPosition(('at', len(trace.finite_part) - 1)), bool_results2)
        assert type(circuit_result) is bool

        assert (not property_actual_bool) == circuit_result

    if matches is not None:
        assert 'unknown' not in matches
        assert 'within_infinite_suffix' not in matches
        circuit_match_pos: list[FencepostPosition] = []

        for index in range(len(trace.finite_part)):
            circuit_result: MaybeBool = evaluate_bool(output_node_id, output_container,
                trace_end, FencepostPosition(('at', index)), bool_results2)
            if circuit_result == True:
                # add 1 to index because match is at end of time step
                circuit_match_pos.append(FencepostPosition(('at', index+1)))

        assert frozenset(circuit_match_pos) == matches


@settings(max_examples=60, deadline=10000)
@given(random_ir_with_trace_simple(final_node_type=Property,
    primitive_filter=lambda node_type:
        not issubclass(node_type, forbidden_primitives),
    trace_min_length=1))
def test_circuit_random_property_evaluation(doc_and_trace: tuple[str, Trace]):
    check_circuit_random_property_evaluation(doc_and_trace, visualize=False)


@example(doc_and_trace=('(document (declare-input 0) (parse-sexpr (let-rec (step0 (seq-bool (true))) step0)))',
    Trace(finite_part=(frozenset(),), suffix='end')))
@settings(max_examples=60, deadline=10000)
@given(random_ir_with_trace_simple(final_node_type=Sequence,
    primitive_filter=lambda node_type:
        not issubclass(node_type, forbidden_primitives),
    trace_min_length=1))
def test_circuit_random_sequence_evaluation(doc_and_trace: tuple[str, Trace]):
    check_circuit_random_property_evaluation(doc_and_trace, visualize=False)
