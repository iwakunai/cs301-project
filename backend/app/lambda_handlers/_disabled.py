"""Shared refusal for functions whose slice has no handler implementation yet."""


def refuse(function_id):
    def handler(event, context):
        raise NotImplementedError(f"{function_id}: slice not enabled")
    return handler
