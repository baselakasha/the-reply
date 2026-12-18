from benchmark import atomic


def test_auc_counts_ties_as_half():
    assert atomic.auc([0.9, 0.8], [0.1]) == 1
    assert atomic.auc([0.5], [0.5]) == 0.5
    assert atomic.auc([0.2], [0.9]) == 0


def test_combine_rewards_the_main_subject_and_penalises_a_shared_area_only():
    on_point = dict(main_subject=0.9, bears_on=0.9, tone_fits=0.9, same_area_only=0.1)
    background = dict(main_subject=0.2, bears_on=0.9, tone_fits=0.9, same_area_only=0.8)
    assert atomic.combine(on_point) > atomic.combine(background)
    assert 0 <= atomic.combine(on_point) <= 1


def test_the_questions_are_atomic_noul_judgments_with_both_outcomes_described():
    for name, question in atomic.QUESTIONS.items():
        assert question.instructions.count("?") == 1, name
        assert question.criteria["true"] and question.criteria["false"], name
