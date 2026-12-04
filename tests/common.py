def finding_options(env):
    """Origin, type and process for a test finding, taken from the options the module installs."""
    return {
        "origin_id": env.ref("iso_sgc.finding_origin_internal_audit").id,
        "type_id": env.ref("iso_sgc.finding_type_minor_nc").id,
        "process_id": env.ref("iso_sgc.finding_process_quality").id,
    }
