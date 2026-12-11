"""Operating permissions and route names for the service."""
from domain import street_plots, stewardships, handbook_entries, plot_dialogues, handoff_notes, field_readings

ALL = ('admin', 'operator', 'viewer')
TEAM = ('admin', 'operator')
ADMIN = ('admin',)

OPERATIONS = {
    'register-tree-plot': (street_plots.register, TEAM),
    'revise-tree-plot': (street_plots.revise, TEAM),
    'withdraw-tree-plot': (street_plots.withdraw, ADMIN),
    'browse-tree-plot': (street_plots.browse, ALL),
    'revisions-tree-plot': (street_plots.revisions, TEAM),
    'get-tree-plot': (street_plots.current, ALL),
    'current-plot-season': (street_plots.evaluate, ALL),
    'register-stewardship': (stewardships.register, ADMIN),
    'revise-stewardship': (stewardships.revise, ADMIN),
    'withdraw-stewardship': (stewardships.withdraw, ADMIN),
    'browse-stewardship': (stewardships.browse, ADMIN),
    'revisions-stewardship': (stewardships.revisions, ADMIN),
    'get-stewardship': (stewardships.current, ADMIN),
    'stewardship-on-day': (stewardships.evaluate, ALL),
    'register-handbook-entry': (handbook_entries.register, ADMIN),
    'revise-handbook-entry': (handbook_entries.revise, ADMIN),
    'withdraw-handbook-entry': (handbook_entries.withdraw, ADMIN),
    'browse-handbook-entry': (handbook_entries.browse, ADMIN),
    'revisions-handbook-entry': (handbook_entries.revisions, ADMIN),
    'get-handbook-entry': (handbook_entries.current, ADMIN),
    'lookup-plot-instructions': (handbook_entries.evaluate, TEAM),
    'register-plot-thread': (plot_dialogues.register, ADMIN),
    'revise-plot-thread': (plot_dialogues.revise, ADMIN),
    'withdraw-plot-thread': (plot_dialogues.withdraw, ADMIN),
    'browse-plot-thread': (plot_dialogues.browse, ADMIN),
    'revisions-plot-thread': (plot_dialogues.revisions, ADMIN),
    'get-plot-thread': (plot_dialogues.current, ADMIN),
    'follow-plot-handoff': (plot_dialogues.evaluate, ALL),
    'register-handoff-note': (handoff_notes.register, ADMIN),
    'revise-handoff-note': (handoff_notes.revise, ADMIN),
    'withdraw-handoff-note': (handoff_notes.withdraw, ADMIN),
    'browse-handoff-note': (handoff_notes.browse, ADMIN),
    'revisions-handoff-note': (handoff_notes.revisions, ADMIN),
    'get-handoff-note': (handoff_notes.current, ADMIN),
    'handoff-note-status': (handoff_notes.evaluate, ALL),
    'record-field-reading': (field_readings.register, TEAM),
    'browse-field-reading': (field_readings.browse, TEAM),
    'get-field-reading': (field_readings.current, TEAM),
    'decide-plot-resurvey': (field_readings.decide_resurvey, TEAM),
    'answer-plot-handoff': (field_readings.answer, ALL),
}

# Mutable evidence, revocations and revisions must be checked on every request.
NO_REPLAY = frozenset(OPERATIONS)
