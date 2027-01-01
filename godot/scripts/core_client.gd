extends Node
## Exactly one request in flight. Blocking pipe IO runs off the main thread.
signal received(reply: Dictionary)
signal failed(message: String)
const PROTOCOL := 1
const TIMEOUT_MS := 8000
var process_id := -1
var pipe: FileAccess
var stderr_pipe: FileAccess
var worker: Thread
var sent_at := 0
var sequence := 0

func start() -> bool:
	var executable := OS.get_environment("MERCENARIES_PYTHON")
	if executable.is_empty():
		var local_python := ProjectSettings.globalize_path("res://../.venv/Scripts/python.exe" if OS.get_name()=="Windows" else "res://../.venv/bin/python").simplify_path()
		executable=local_python if FileAccess.file_exists(local_python) else ("python" if OS.get_name()=="Windows" else "python3")
	var script := ProjectSettings.globalize_path("res://../godot_bridge.py").simplify_path()
	if not FileAccess.file_exists(script):
		failed.emit("Не найден godot_bridge.py. Запускайте проект из клона репозитория.")
		return false
	var started := OS.execute_with_pipe(executable, PackedStringArray(["-u", script]), true)
	if started.is_empty():
		failed.emit("Не удалось запустить Python 3.10+. Укажите MERCENARIES_PYTHON.")
		return false
	process_id = int(started["pid"])
	pipe = started["stdio"]
	stderr_pipe = started["stderr"]
	return true

func pending() -> bool:
	return worker != null

func send(op: String, data: Dictionary = {}) -> bool:
	if pending() or process_id < 0 or pipe == null:
		return false
	sequence += 1
	var request := data.duplicate(true)
	request.merge({"protocol": PROTOCOL, "op": op, "id": sequence}, true)
	worker = Thread.new()
	sent_at = Time.get_ticks_msec()
	var error := worker.start(_exchange.bind(pipe, JSON.stringify(request)))
	if error != OK:
		worker = null
		failed.emit("Не удалось запустить обмен с боевым ядром.")
		return false
	return true

func _exchange(channel: FileAccess, line: String) -> Dictionary:
	channel.store_line(line)
	var response := channel.get_line()
	if response.is_empty():
		return {"error": "Python закрыл канал связи."}
	var parsed: Variant = JSON.parse_string(response)
	if not parsed is Dictionary:
		return {"error": "Некорректный ответ боевого ядра."}
	return parsed

func _process(_delta: float) -> void:
	if worker == null:
		return
	if not worker.is_alive():
		var result: Variant = worker.wait_to_finish()
		worker = null
		if not result is Dictionary or result.has("error") or int(result.get("id", -1)) != sequence:
			var message := str(result.get("error", "Нарушена последовательность ответов.")) if result is Dictionary else "Ошибка обмена."
			close()
			failed.emit(message)
		else:
			received.emit(result)
	elif Time.get_ticks_msec() - sent_at > TIMEOUT_MS:
		close()
		failed.emit("Боевое ядро не ответило вовремя. Перезапустите бой.")

func close() -> void:
	# Closing the child releases a blocked read before joining the worker.
	if process_id >= 0 and OS.is_process_running(process_id):
		OS.kill(process_id)
	process_id = -1
	if worker != null:
		worker.wait_to_finish()
		worker = null
	pipe = null
	stderr_pipe = null

func _exit_tree() -> void:
	close()
