class LabServiceError(ValueError):
    status_code = 400


class LabBadRequestError(LabServiceError):
    status_code = 400


class LabNotFoundError(LabServiceError):
    status_code = 404


class LabConflictError(LabServiceError):
    status_code = 409


class LabUpstreamError(LabServiceError):
    status_code = 502
