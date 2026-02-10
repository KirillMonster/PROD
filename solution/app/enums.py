from enum import StrEnum, IntEnum

class StatusEnums(IntEnum):
	
	BAD_REQUEST = 400
	UNAUTHORIZED = 401
	FORBIDDEN = 403
	NOT_FOUND = 404
	EMAIL_ALREADY_EXISTS = 409
	RULE_NAME_ALREADY_EXISTS = 409
	VALIDATION_FAILED = 422
	USER_INACTIVE = 423
	INTERNAL_SERVER_ERROR = 500
	

StatusCodes = {
    StatusEnums.BAD_REQUEST: {
        'message': 'Невалидный JSON, неподдерживаемый Content-Type',
    },
    StatusEnums.EMAIL_ALREADY_EXISTS: {
        'message': 'Пользователь с таким email уже существует'
    },
    StatusEnums.RULE_NAME_ALREADY_EXISTS: {
        'message': 'Правило с таким именем уже существует'
    },
    StatusEnums.VALIDATION_FAILED: {
        'message': 'Некоторые поля не прошли валидацию'
    },
    StatusEnums.USER_INACTIVE: {
        'message': 'Пользователь деактивирован'
    },
    StatusEnums.UNAUTHORIZED: {
        'message': 'Токен отсутствует или невалиден'
    },
    StatusEnums.FORBIDDEN: {
        'message': 'Недостаточно прав для выполнения операции'
    },
    StatusEnums.NOT_FOUND: {
        'message': 'Ресурс не найден'
    },
    StatusEnums.INTERNAL_SERVER_ERROR: {
        'message': 'Внутренняя ошибка сервера'
    }
}