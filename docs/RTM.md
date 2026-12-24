# Requirements Traceability Matrix (RTM): Phase 1

Written by `tools/rtm.py` from `SRS.md` and the tests. Do not edit it by hand.

Requirements verified by demonstration, inspection or analysis are checked by the owner. A test listed for them is extra evidence.

| SRS | PRD | Design | Verification | Automated tests |
|---|---|---|---|---|
| SRS-PRG-001 | FR-PRG-01 | services/programs.py, overview.py | Test | `services/test_inputs.py::test_SRS_PRG_001_every_missing_field_is_named`<br>`services/test_programs.py::test_SRS_PRG_001_program_is_stored_with_all_its_fields`<br>`ui/test_program_screen.py::test_SRS_PRG_001_create_a_program_from_the_form` |
| SRS-PRG-002 | FR-PRG-01 | services/programs.py, overview.py | Test | `services/test_hazards.py::test_SRS_PRG_002_configuration_is_locked_by_a_submitted_analysis`<br>`services/test_programs.py::test_SRS_PRG_002_program_has_several_configurations` |
| SRS-PRG-003 | FR-PRG-01 | services/programs.py, overview.py | Test | `services/test_inputs.py::test_SRS_PRG_003_impossible_limits_are_rejected`<br>`services/test_programs.py::test_SRS_PRG_003_limits_are_stored` |
| SRS-PRG-004 | FR-PRG-01 | services/programs.py, overview.py | Test | `services/test_programs.py::test_SRS_PRG_004_archived_program_is_read_only`<br>`ui/test_program_screen.py::test_SRS_PRG_004_archived_program_cannot_be_edited_on_screen` |
| SRS-PRG-005 | FR-PRG-01 | services/programs.py, overview.py | Test | `domain/test_units.py::test_SRS_PRG_005_values_are_shown_in_the_program_units`<br>`services/test_requirements.py::test_SRS_PRG_005_warnings_use_the_program_units`<br>`ui/test_program_screen.py::test_SRS_PRG_005_limits_are_entered_in_the_program_units` |
| SRS-PRG-006 | FR-PRG-02 | services/programs.py, overview.py | Test | `services/test_overview.py::test_SRS_PRG_006_counts_requirements_by_status`<br>`services/test_overview.py::test_SRS_PRG_006_latest_activity_is_newest_first_and_per_program`<br>`services/test_test_points.py::test_SRS_PRG_006_overview_shows_point_changes`<br>`ui/test_main_window.py::test_SRS_PRG_006_overview_leads_to_each_built_screen` |
| SRS-FTR-001 | FR-REQ-01 | services/requirements.py, limits.py | Test | `services/test_inputs.py::test_SRS_FTR_001_test_conditions_are_optional`<br>`services/test_inputs.py::test_SRS_FTR_001_every_other_field_is_required`<br>`services/test_requirements.py::test_SRS_FTR_001_requirement_is_stored_with_all_its_fields`<br>`services/test_requirements.py::test_SRS_FTR_001_requirement_without_conditions_is_stored`<br>`ui/test_requirements_screen.py::test_SRS_FTR_001_submit_without_test_conditions` |
| SRS-FTR-002 | FR-REQ-01 | services/requirements.py, limits.py | Test | `services/test_requirements.py::test_SRS_FTR_002_numbers_count_up_within_each_program` |
| SRS-FTR-003 | FR-REQ-02 | services/requirements.py, limits.py | Test | `domain/test_statuses.py::test_SRS_FTR_003_requirement_flow`<br>`services/test_requirements.py::test_SRS_FTR_003_review_return_edit_and_accept`<br>`services/test_requirements.py::test_SRS_FTR_003_steps_cannot_be_skipped`<br>`services/test_requirements.py::test_SRS_FTR_003_returned_requirement_must_be_edited_first`<br>`ui/test_requirements_screen.py::test_SRS_FTR_003_screen_offers_only_the_allowed_steps` |
| SRS-FTR-004 | FR-REQ-03 | services/requirements.py, limits.py | Test | `services/test_requirements.py::test_SRS_FTR_004_return_reason_needs_10_characters` |
| SRS-FTR-005 | FR-REQ-02 | services/requirements.py, limits.py | Test | `services/test_test_points.py::test_SRS_FTR_005_first_point_makes_the_requirement_planned` |
| SRS-FTR-006 | FR-LOG-02 | services/requirements.py, limits.py | Test | `services/test_flight_log.py::test_SRS_FTR_006_requirement_is_satisfied_when_all_points_are_cleared` |
| SRS-FTR-007 | FR-TP-01 | services/requirements.py, limits.py | Test | `services/test_test_points.py::test_SRS_FTR_007_unaccepted_requirement_cannot_have_points` |
| SRS-FTR-008 | FR-REQ-01 | services/requirements.py, limits.py | Test | `services/test_requirements.py::test_SRS_FTR_008_warns_outside_the_program_limits`<br>`services/test_requirements.py::test_SRS_FTR_008_mach_is_compared_with_mmo`<br>`services/test_requirements.py::test_SRS_FTR_008_unspecified_conditions_are_not_checked`<br>`services/test_requirements.py::test_SRS_FTR_008_half_filled_ranges_are_still_checked`<br>`ui/test_requirements_screen.py::test_SRS_FTR_008_form_warns_before_it_submits` |
| SRS-TP-001 | FR-TP-01 | services/test_points.py, limits.py | Test | `services/test_test_points.py::test_SRS_TP_001_single_values_are_prefilled_and_ranges_are_not`<br>`ui/test_test_points_screen.py::test_SRS_TP_001_form_prefills_from_the_requirement`<br>`ui/test_test_points_screen.py::test_SRS_TP_001_another_requirement_replaces_only_untouched_values` |
| SRS-TP-002 | FR-TP-01 | services/test_points.py, limits.py | Test | `services/test_test_points.py::test_SRS_TP_002_ids_count_per_technique_and_are_not_reused`<br>`services/test_test_points.py::test_SRS_TP_002_technique_cannot_change` |
| SRS-TP-003 | FR-TP-02 | services/test_points.py, limits.py | Test | `services/test_test_points.py::test_SRS_TP_003_a_point_needs_a_requirement`<br>`services/test_test_points.py::test_SRS_TP_003_requirement_must_be_of_this_program` |
| SRS-TP-004 | FR-HA-02 | services/test_points.py, limits.py | Test | `services/test_test_points.py::test_SRS_TP_004_technique_comes_from_the_library` |
| SRS-TP-005 | FR-TP-01 | services/test_points.py, limits.py | Test | `domain/test_statuses.py::test_SRS_TP_005_test_point_flow`<br>`services/test_flight_log.py::test_SRS_TP_005_point_is_cleared_after_all_required_good_runs`<br>`services/test_flight_log.py::test_SRS_TP_005_point_returns_to_planned_without_an_approved_analysis` |
| SRS-TP-006 | FR-HA-06 | services/test_points.py, limits.py | Test | `services/test_hazards.py::test_SRS_TP_006_approval_and_revision_move_the_points`<br>`services/test_hazards.py::test_SRS_TP_006_revision_leaves_flown_points` |
| SRS-TP-007 | FR-TP-03 | services/test_points.py, limits.py | Demonstration | `domain/test_atmosphere.py::test_SRS_TP_007_mach_to_kcas`<br>`domain/test_atmosphere.py::test_SRS_TP_007_the_lower_speed_limit_counts`<br>`ui/test_test_points_screen.py::test_SRS_TP_007_plot_converts_mach_and_counts_what_is_missing`<br>`ui/test_test_points_screen.py::test_SRS_TP_007_selecting_in_the_plot_selects_the_row` |
| SRS-TP-008 | FR-TP-01 | services/test_points.py, limits.py | Test | `services/test_test_points.py::test_SRS_TP_008_warns_outside_the_limits`<br>`ui/test_test_points_screen.py::test_SRS_TP_008_form_warns_before_it_saves` |
| SRS-TP-009 | FR-TP-01 | services/test_points.py, limits.py | Test | `services/test_test_points.py::test_SRS_TP_009_grid_makes_every_combination`<br>`services/test_test_points.py::test_SRS_TP_009_grid_checks_its_input`<br>`ui/test_test_points_screen.py::test_SRS_TP_009_grid_shows_a_preview_first` |
| SRS-TP-010 | FR-TP-01 | services/test_points.py, limits.py | Test | `services/test_hazards.py::test_SRS_TP_010_conditions_are_locked_while_submitted`<br>`services/test_test_points.py::test_SRS_TP_010_planned_point_can_change`<br>`services/test_test_points.py::test_SRS_TP_010_only_notes_change_after_planned`<br>`ui/test_test_points_screen.py::test_SRS_TP_010_locked_point_only_offers_notes` |
| SRS-TP-011 | FR-TP-01 | services/test_points.py, limits.py | Test | `services/test_hazards.py::test_SRS_TP_011_covered_point_cannot_be_deleted`<br>`services/test_test_points.py::test_SRS_TP_011_delete_only_while_planned_and_keep_the_audit`<br>`ui/test_test_points_screen.py::test_SRS_TP_011_delete_asks_first` |
| SRS-HA-001 | FR-HA-01 | services/hazards.py, risk.py, coverage.py | Test | `services/test_hazards.py::test_SRS_HA_001_points_share_a_technique_and_have_one_analysis` |
| SRS-HA-002 | FR-HA-01 | services/hazards.py, risk.py, coverage.py | Test | `services/test_hazards.py::test_SRS_HA_002_new_analysis` |
| SRS-HA-003 | FR-HA-01 | services/hazards.py, risk.py, coverage.py | Test | `services/test_hazards.py::test_SRS_HA_003_risk_cannot_rise_after_mitigation` |
| SRS-HA-004 | FR-HA-02 | services/hazards.py, risk.py, coverage.py | Test | `services/test_hazards.py::test_SRS_HA_004_suggestions_match_technique_and_region` |
| SRS-HA-005 | FR-HA-02 | services/hazards.py, risk.py, coverage.py | Test | `services/test_hazards.py::test_SRS_HA_005_library_hazard_is_copied_with_its_version` |
| SRS-HA-006 | FR-HA-01 | services/hazards.py, risk.py, coverage.py | Test | `services/test_hazards.py::test_SRS_HA_006_hazards_can_be_added_edited_and_removed` |
| SRS-HA-007 | FR-HA-03 | services/hazards.py, risk.py, coverage.py | Test | `domain/test_risk.py::test_SRS_HA_007_default_matrix_matches_sdd`<br>`domain/test_risk.py::test_SRS_HA_007_program_can_use_its_own_matrix`<br>`services/test_hazards.py::test_SRS_HA_007_matrix_change_reaches_drafts_only`<br>`services/test_programs.py::test_SRS_HA_007_risk_matrix_can_be_changed_per_program` |
| SRS-HA-008 | FR-HA-03 | services/hazards.py, risk.py, coverage.py | Test | `domain/test_risk.py::test_SRS_HA_008_overall_risk_is_the_highest`<br>`services/test_hazards.py::test_SRS_HA_008_overall_risk_can_only_be_raised` |
| SRS-HA-009 | FR-HA-04 | services/hazards.py, risk.py, coverage.py | Test | `domain/test_statuses.py::test_SRS_HA_009_ftha_flow`<br>`services/test_hazards.py::test_SRS_HA_009_rejection_needs_a_reason_and_leads_to_draft` |
| SRS-HA-010 | FR-HA-04 | services/hazards.py, risk.py, coverage.py | Test | `services/test_hazards.py::test_SRS_HA_010_incomplete_analysis_cannot_be_submitted` |
| SRS-HA-011 | FR-HA-04 | services/hazards.py, risk.py, coverage.py | Test | `services/test_hazards.py::test_SRS_HA_011_contributors_and_other_roles_cannot_approve`<br>`services/test_hazards.py::test_SRS_HA_011_someone_who_only_edited_cannot_approve` |
| SRS-HA-012 | FR-HA-05 | services/hazards.py, risk.py, coverage.py | Test | `services/test_hazards.py::test_SRS_HA_012_approved_analysis_is_read_only`<br>`services/test_hazards.py::test_SRS_HA_012_new_revision_keeps_the_old_one_as_approved` |
| SRS-HA-013 | FR-HA-02 | services/hazards.py, risk.py, coverage.py | Inspection | `ui/test_hazard_screen.py::test_analysis_from_draft_to_new_revision` |
| SRS-HA-014 | FR-HA-01 | services/hazards.py, risk.py, coverage.py | Demonstration | `documents/test_documents.py::test_SRS_HA_014_ftha_pdf_shows_whether_it_is_approved` |
| SRS-HL-001 | FR-HA-02 | services/library.py, domain/envelope.py | Inspection | None |
| SRS-HL-002 | FR-HA-02 | services/library.py, domain/envelope.py | Test | `services/test_library.py::test_SRS_HL_002_new_hazard_gets_the_next_id` |
| SRS-HL-003 | FR-HA-02 | services/library.py, domain/envelope.py | Test | `domain/test_envelope.py::test_SRS_HL_003_regions`<br>`domain/test_envelope.py::test_SRS_HL_003_regions_are_unknown_without_limits`<br>`services/test_library.py::test_SRS_HL_003_technique_comes_from_the_list` |
| SRS-HL-004 | FR-HA-05 | services/library.py, domain/envelope.py | Test | `services/test_library.py::test_SRS_HL_004_edit_makes_a_new_version_and_leaves_copies` |
| SRS-HL-005 | FR-HA-02 | services/library.py, domain/envelope.py | Test | `services/test_library.py::test_SRS_HL_005_retired_hazard_stays_stored_but_is_not_suggested`<br>`ui/test_library_and_cards_screens.py::test_SRS_HL_005_library_screen_edits_a_hazard` |
| SRS-HL-006 | FR-DAT-01 | services/library.py, domain/envelope.py | Inspection | `services/test_library.py::test_SRS_HL_006_library_starts_with_the_techniques`<br>`services/test_library.py::test_SRS_HL_006_starter_library_covers_every_technique` |
| SRS-CARD-001 | FR-CARD-01 | services/test_cards.py, documents/sequence_pdf.py | Test | `services/test_test_cards.py::test_SRS_CARD_001_card_is_prefilled_from_its_point` |
| SRS-CARD-002 | FR-CARD-01 | services/test_cards.py, documents/sequence_pdf.py | Test | `services/test_test_cards.py::test_SRS_CARD_002_card_number_and_analysis` |
| SRS-CARD-003 | FR-CARD-01 | services/test_cards.py, documents/sequence_pdf.py | Inspection | `documents/test_documents.py::test_SRS_SEQ_008_sequence_pdf_has_a_summary_and_every_card_in_order` |
| SRS-CARD-004 | NFR-04 | services/test_cards.py, documents/sequence_pdf.py | Inspection | None |
| SRS-CARD-005 | FR-HA-06 | services/test_cards.py, documents/sequence_pdf.py | Test | `services/test_test_cards.py::test_SRS_CARD_005_card_before_approval`<br>`ui/test_library_and_cards_screens.py::test_SRS_CARD_005_cards_screen_shows_the_approval` |
| SRS-SEQ-001 | FR-SEQ-01 | services/sequencing.py, coverage.py, documents/sequence_pdf.py | Test | `services/test_sequencing.py::test_SRS_SEQ_001_flight_is_created_with_its_crew` |
| SRS-SEQ-002 | FR-SEQ-01 | services/sequencing.py, coverage.py, documents/sequence_pdf.py | Test | `services/test_sequencing.py::test_SRS_SEQ_002_cards_are_added_ordered_and_removed`<br>`services/test_sequencing.py::test_SRS_SEQ_002_a_point_is_in_one_open_sequence` |
| SRS-SEQ-003 | FR-HA-06 | services/sequencing.py, coverage.py, documents/sequence_pdf.py | Test | `services/test_flight_log.py::test_SRS_SEQ_003_result_needs_an_approved_analysis`<br>`services/test_hazards.py::test_SRS_SEQ_003_reason_names_the_analysis_that_is_not_approved`<br>`services/test_sequencing.py::test_SRS_SEQ_003_gate_blocks_unapproved_ftha`<br>`ui/test_whole_workflow.py::test_SRS_SEQ_003_gate_message_is_shown_on_the_screen` |
| SRS-SEQ-004 | FR-SEQ-02 | services/sequencing.py, coverage.py, documents/sequence_pdf.py | Test | `services/test_sequencing.py::test_SRS_SEQ_004_prerequisites_cannot_go_in_circles`<br>`ui/test_whole_workflow.py::test_SRS_SEQ_004_prerequisites_are_edited_on_the_screen` |
| SRS-SEQ-005 | FR-SEQ-02 | services/sequencing.py, coverage.py, documents/sequence_pdf.py | Test | `services/test_sequencing.py::test_SRS_SEQ_005_warns_when_a_prerequisite_is_not_met` |
| SRS-SEQ-006 | FR-SEQ-02 | services/sequencing.py, coverage.py, documents/sequence_pdf.py | Test | `services/test_sequencing.py::test_SRS_SEQ_006_buildup_warning_must_be_acknowledged` |
| SRS-SEQ-007 | FR-SEQ-02 | services/sequencing.py, coverage.py, documents/sequence_pdf.py | Test | `services/test_sequencing.py::test_SRS_SEQ_007_warns_for_high_risk` |
| SRS-SEQ-008 | FR-SEQ-03 | services/sequencing.py, coverage.py, documents/sequence_pdf.py | Test | `documents/test_documents.py::test_SRS_SEQ_008_sequence_pdf_has_a_summary_and_every_card_in_order`<br>`documents/test_documents.py::test_SRS_SEQ_008_long_card_keeps_its_heading_on_the_next_page` |
| SRS-SEQ-009 | FR-HA-06 | services/sequencing.py, coverage.py, documents/sequence_pdf.py | Test | `services/test_sequencing.py::test_SRS_SEQ_009_document_is_refused_after_a_revision` |
| SRS-SEQ-010 | FR-SEQ-03 | services/sequencing.py, coverage.py, documents/sequence_pdf.py | Test | `services/test_sequencing.py::test_SRS_SEQ_010_empty_sequence_has_no_document` |
| SRS-LOG-001 | FR-LOG-01 | services/flight_log.py | Test | `services/test_flight_log.py::test_SRS_LOG_001_flight_details_are_saved` |
| SRS-LOG-002 | FR-LOG-01 | services/flight_log.py | Test | `services/test_flight_log.py::test_SRS_LOG_003_result_moves_the_point` |
| SRS-LOG-003 | FR-LOG-02 | services/flight_log.py | Test | `services/test_flight_log.py::test_SRS_LOG_003_result_moves_the_point`<br>`services/test_flight_log.py::test_SRS_LOG_003_result_can_be_corrected_before_closing` |
| SRS-LOG-004 | FR-LOG-01 | services/flight_log.py | Test | `services/test_flight_log.py::test_SRS_LOG_004_free_text_entries_are_in_time_order` |
| SRS-LOG-005 | FR-LOG-01 | services/flight_log.py | Test | `services/test_flight_log.py::test_SRS_LOG_005_closing_needs_a_complete_log_and_the_fte`<br>`services/test_flight_log.py::test_SRS_LOG_005_closed_log_only_takes_notes` |
| SRS-LOG-006 | FR-LOG-01 | services/flight_log.py | Test | `services/test_flight_log.py::test_SRS_LOG_006_warns_when_time_on_condition_is_outside_the_flight` |
| SRS-RPT-001 | FR-RPT-01 | documents/post_flight_report.py | Demonstration | `documents/test_documents.py::test_SRS_RPT_001_open_flight_has_no_report` |
| SRS-RPT-002 | FR-RPT-01 | documents/post_flight_report.py | Inspection | `documents/test_documents.py::test_SRS_RPT_002_report_contains_every_part` |
| SRS-RPT-003 | FR-RPT-01 | documents/post_flight_report.py | Test | `services/test_flight_log.py::test_SRS_RPT_003_debrief_can_be_written_after_closing` |
| SRS-TRC-001 | FR-TRC-01 | services/traceability.py, documents/csv_export.py | Demonstration | None |
| SRS-TRC-002 | FR-TRC-01 | services/traceability.py, documents/csv_export.py | Test | `documents/test_documents.py::test_SRS_TRC_002_matrix_can_be_filtered_and_exported` |
| SRS-DAT-001 | FR-DAT-01 | services/sample.py | Demonstration | `services/test_sample_and_backup.py::test_SRS_DAT_001_sample_is_loaded_once` |
| SRS-DAT-002 | FR-DAT-01 | services/sample.py | Demonstration | `services/test_sample_and_backup.py::test_SRS_DAT_002_sample_shows_the_safety_gate` |
| SRS-DATA-001 | — | data/, services/audit.py, backup.py | Test | `services/test_programs.py::test_SRS_DATA_001_records_store_who_and_when` |
| SRS-DATA-002 | — | data/, services/audit.py, backup.py | Test | `services/test_requirements.py::test_SRS_DATA_002_every_status_change_is_audited` |
| SRS-DATA-003 | — | data/, services/audit.py, backup.py | Test | `services/test_programs.py::test_SRS_DATA_003_times_are_utc_and_labelled_z` |
| SRS-DATA-004 | — | data/, services/audit.py, backup.py | Test | `domain/test_units.py::test_SRS_DATA_004_imperial_values_convert_to_si_and_back` |
| SRS-DATA-005 | — | data/, services/audit.py, backup.py | Test | `services/test_test_cards.py::test_SRS_DATA_005_unused_card_can_be_deleted` |
| SRS-DATA-006 | — | data/, services/audit.py, backup.py | Demonstration | `services/test_sample_and_backup.py::test_SRS_DATA_006_backup_is_one_complete_file`<br>`ui/test_whole_workflow.py::test_SRS_DATA_006_backup_from_the_screen` |
| SRS-IF-001 | — | documents/, ui/widgets/export.py | Demonstration | None |
| SRS-IF-002 | — | documents/, ui/widgets/export.py | Test | `documents/test_documents.py::test_SRS_TRC_002_matrix_can_be_filtered_and_exported` |
| SRS-IF-003 | — | documents/, ui/widgets/export.py | Analysis | None |
| SRS-NFR-001 | NFR-01 | SDD sections 3, 9 and 12 to 14 | Demonstration | None |
| SRS-NFR-002 | NFR-02 | SDD sections 3, 9 and 12 to 14 | Demonstration | None |
| SRS-NFR-003 | — | SDD sections 3, 9 and 12 to 14 | Test | `ui/test_start_up.py::test_SRS_NFR_003_app_starts_in_under_5_seconds` |
| SRS-NFR-004 | — | SDD sections 3, 9 and 12 to 14 | Test | `documents/test_documents.py::test_SRS_NFR_004_pdf_with_20_cards_is_quick` |
| SRS-NFR-005 | NFR-03 | SDD sections 3, 9 and 12 to 14 | Inspection | `ui/test_main_window.py::test_SRS_NFR_005_header_shows_program_screen_and_actor` |
| SRS-NFR-006 | — | SDD sections 3, 9 and 12 to 14 | Inspection | None |
| SRS-NFR-007 | NFR-05 | SDD sections 3, 9 and 12 to 14 | Inspection | None |
