import re
from typing import Optional, Any, Tuple
from dataclasses import dataclass

FIELDS_CONFIG = {
	"amount": {"type": "number"},
	"user.age": {"type": "number"},
	"user.region": {"type": "string"},
	"currency": {"type": "string"},
	"merchantId": {"type": "string"},
	"ipAddress": {"type": "string"},
	"deviceId": {"type": "string"},
}

OPS_NUMERIC = {">", ">=", "<", "<=", "=", "!="}
OPS_STRING = {"=", "!="}


class DSLError(Exception):
	def __init__(self, message: str, code: str, position: int, near: str):
		self.message = message
		self.code = code
		self.position = position
		self.near = near
		super().__init__(message)


class Node:
	def evaluate(self, ctx: 'RuleEvaluationContext') -> bool:
		raise NotImplementedError
	
	def __str__(self) -> str:
		raise NotImplementedError


@dataclass
class ComparisonNode(Node):
	field: str
	operator: str
	value: Any
	
	def evaluate(self, ctx: 'RuleEvaluationContext') -> bool:
		actual_val = ctx.get_value(self.field)
		
		if actual_val is None:
			return False
		
		target_val = self.value
		
		if self.operator == "=":
			return str(actual_val) == str(target_val)
		elif self.operator == "!=":
			return str(actual_val) != str(target_val)
		
		try:
			a_num = float(actual_val)
			t_num = float(target_val)
			if self.operator == ">": return a_num > t_num
			if self.operator == ">=": return a_num >= t_num
			if self.operator == "<": return a_num < t_num
			if self.operator == "<=": return a_num <= t_num
		except (ValueError, TypeError):
			return False
		
		return False
	
	def __str__(self) -> str:
		val_str = f"'{self.value}'" if isinstance(self.value, str) else str(self.value)
		if isinstance(self.value, float) and self.value.is_integer():
			val_str = str(int(self.value))
		return f"{self.field} {self.operator} {val_str}"


@dataclass
class LogicNode(Node):
	op: str
	left: Node
	right: Node
	
	def evaluate(self, ctx: 'RuleEvaluationContext') -> bool:
		if self.op == "AND":
			return self.left.evaluate(ctx) and self.right.evaluate(ctx)
		elif self.op == "OR":
			return self.left.evaluate(ctx) or self.right.evaluate(ctx)
		return False
	
	def __str__(self) -> str:
		l_str = str(self.left)
		r_str = str(self.right)
		if isinstance(self.left, LogicNode) and self._priority(self.left.op) < self._priority(self.op):
			l_str = f"({l_str})"
		if isinstance(self.right, LogicNode) and self._priority(self.right.op) < self._priority(self.op):
			r_str = f"({r_str})"
		return f"{l_str} {self.op} {r_str}"
	
	def _priority(self, op):
		if op == "OR": return 1
		if op == "AND": return 2
		return 3


@dataclass
class NotNode(Node):
	child: Node
	
	def evaluate(self, ctx: 'RuleEvaluationContext') -> bool:
		return not self.child.evaluate(ctx)
	
	def __str__(self) -> str:
		c_str = str(self.child)
		if isinstance(self.child, LogicNode):
			c_str = f"({c_str})"
		return f"NOT {c_str}"


class RuleEvaluationContext:
	def __init__(self, transaction: dict, user: Optional[dict]):
		self.transaction = transaction
		self.user = user or {}
	
	def get_value(self, field_name: str) -> Any:
		if field_name.startswith("user."):
			key = field_name.split(".", 1)[1]
			return self.user.get(key)
		return self.transaction.get(field_name)


TOKEN_SPECS = [
	("SKIP", r"\s+"),
	("AND", r"AND(?=\s|$)"),
	("OR", r"OR(?=\s|$)"),
	("NOT", r"NOT(?=\s|$)"),
	("LPAREN", r"\("),
	("RPAREN", r"\)"),
	("OP", r"(>=|<=|!=|=|>|<)"),
	("FIELD", r"[a-zA-Z][a-zA-Z0-9_.]*"),
	("NUMBER", r"\d+(\.\d+)?"),
	("STRING", r"'[^']*'"),
	("MISMATCH", r"."),
]


class DSLParser:
	def __init__(self, expression: str):
		self.expression = expression
		self.tokens = self._tokenize(expression)
		self.pos = 0
	
	def _tokenize(self, text: str):
		tokens = []
		pos = 0
		while pos < len(text):
			match = None
			for kind, regex in TOKEN_SPECS:
				flags = re.IGNORECASE if kind in ["AND", "OR", "NOT"] else 0
				pattern = re.compile(regex, flags)
				match = pattern.match(text, pos)
				if match:
					val = match.group(0)
					if kind == "MISMATCH":
						start = max(0, pos - 2)
						end = min(len(text), pos + 3)
						near = text[start:end]
						raise DSLError("Неожиданный символ", "DSL_PARSE_ERROR", pos, near)
					if kind != "SKIP":
						if kind in ["AND", "OR", "NOT"]:
							val = val.upper()
						tokens.append((kind, val, pos))
					pos = match.end()
					break
			if not match:
				raise DSLError("Неизвестный токен", "DSL_PARSE_ERROR", pos, text[pos:pos + 5])
		return tokens
	
	def _curr(self):
		return self.tokens[self.pos] if self.pos < len(self.tokens) else None
	
	def _eat(self, expected_kind):
		curr = self._curr()
		if curr and curr[0] == expected_kind:
			self.pos += 1
			return curr
		
		pos = curr[2] if curr else len(self.expression)
		near_text = curr[1] if curr else "EOF"
		start = max(0, pos - 2)
		end = min(len(self.expression), pos + 2 + len(near_text))
		context = self.expression[start:end]
		
		raise DSLError(f"Ожидалось {expected_kind}, получено {near_text}", "DSL_PARSE_ERROR", pos, context)
	
	def parse(self) -> Node:
		if not self.tokens:
			raise DSLError("Пустое выражение", "DSL_PARSE_ERROR", 0, "")
		node = self._expr()
		if self.pos < len(self.tokens):
			curr = self._curr()
			raise DSLError("Неожиданный токен после выражения", "DSL_PARSE_ERROR", curr[2], curr[1])
		return node
	
	def _expr(self):
		node = self._term()
		while self._curr() and self._curr()[0] == "OR":
			self._eat("OR")
			right = self._term()
			node = LogicNode("OR", node, right)
		return node
	
	def _term(self):
		node = self._factor()
		while self._curr() and self._curr()[0] == "AND":
			self._eat("AND")
			right = self._factor()
			node = LogicNode("AND", node, right)
		return node
	
	def _factor(self):
		curr = self._curr()
		if not curr:
			raise DSLError("Неожиданный конец строки", "DSL_PARSE_ERROR", len(self.expression), "EOF")
		if curr[0] == "NOT":
			self._eat("NOT")
			return NotNode(self._factor())
		elif curr[0] == "LPAREN":
			self._eat("LPAREN")
			node = self._expr()
			self._eat("RPAREN")
			return node
		elif curr[0] == "FIELD":
			return self._comparison()
		else:
			raise DSLError("Ожидалось поле, NOT или (", "DSL_PARSE_ERROR", curr[2], curr[1])
	
	def _comparison(self):
		field_token = self._eat("FIELD")
		field_name = field_token[1]
		field_pos = field_token[2]
		if field_name not in FIELDS_CONFIG:
			raise DSLError(f"Неизвестное поле '{field_name}'", "DSL_INVALID_FIELD", field_pos, field_name)
		
		op_token = self._eat("OP")
		op_val = op_token[1]
		op_pos = op_token[2]
		
		val_token = self._curr()
		if not val_token or val_token[0] not in ["NUMBER", "STRING"]:
			pos = val_token[2] if val_token else len(self.expression)
			near = val_token[1] if val_token else "EOF"
			raise DSLError("Ожидалось число или строка", "DSL_PARSE_ERROR", pos, near)
		
		self._eat(val_token[0])
		raw_val = val_token[1]
		parsed_val = None
		field_type = FIELDS_CONFIG[field_name]["type"]
		
		if val_token[0] == "STRING":
			parsed_val = raw_val[1:-1]
			if field_type == "number":
				raise DSLError(f"Нельзя сравнивать числовое поле '{field_name}' со строкой", "DSL_INVALID_OPERATOR", op_pos,
				               f"{field_name} {op_val} {raw_val}")
			if op_val not in OPS_STRING:
				raise DSLError(f"Оператор '{op_val}' неприменим к строкам", "DSL_INVALID_OPERATOR", op_pos, op_val)
		elif val_token[0] == "NUMBER":
			parsed_val = float(raw_val)
			if field_type == "string":
				raise DSLError(f"Нельзя сравнивать строковое поле '{field_name}' с числом", "DSL_INVALID_OPERATOR", op_pos,
				               f"{field_name} {op_val} {raw_val}")
		return ComparisonNode(field_name, op_val, parsed_val)


def validate_dsl(dsl_expression: str) -> dict:
	if not dsl_expression or not dsl_expression.strip():
		return {
			"isValid": False,
			"normalizedExpression": None,
			"errors": [{
				"code": "DSL_PARSE_ERROR",
				"message": "Пустое выражение",
				"position": 0,
				"near": ""
			}]
		}
	try:
		parser = DSLParser(dsl_expression)
		ast = parser.parse()
		normalized = str(ast)
		return {
			"isValid": True,
			"normalizedExpression": normalized,
			"errors": []
		}
	except DSLError as e:
		return {
			"isValid": False,
			"normalizedExpression": None,
			"errors": [{
				"code": e.code,
				"message": e.message,
				"position": e.position,
				"near": e.near
			}]
		}
	except Exception as e:
		return {
			"isValid": False,
			"normalizedExpression": None,
			"errors": [{
				"code": "DSL_PARSE_ERROR",
				"message": str(e),
				"position": 0,
				"near": "unknown"
			}]
		}


def evaluate_rule(dsl_expression: str, transaction: dict, user: dict) -> Tuple[bool, str]:
	val_res = validate_dsl(dsl_expression)
	if not val_res["isValid"]:
		err = val_res["errors"][0]
		return False, f"Ошибка DSL: {err['message']} (около {err.get('near', '?')})"
	
	try:
		parser = DSLParser(dsl_expression)
		ast = parser.parse()
		ctx = RuleEvaluationContext(transaction, user)
		result = ast.evaluate(ctx)
		desc = f"{val_res['normalizedExpression']}, результат: {str(result).lower()}"
		return result, desc
	except Exception as e:
		return False, f"Ошибка вычисления: {str(e)}"