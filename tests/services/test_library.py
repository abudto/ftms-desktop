def test_SRS_HL_006_library_starts_with_the_techniques(services):
    codes = {technique.code for technique in services.library.techniques()}
    assert codes == {"STALL", "ACCEL", "CLIMB", "TO", "LDG", "LEVEL", "SYS"}
