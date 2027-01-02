extends Node
## Short original synthetic foley, cached on startup; never changes combat RNG.
var enabled := true
var streams: Dictionary={}
var players: Array[AudioStreamPlayer]=[]
var cursor := 0

func _ready() -> void:
	for i in 4:
		var player := AudioStreamPlayer.new()
		player.volume_db=-14.0
		add_child(player)
		players.append(player)
	var rng := RandomNumberGenerator.new()
	rng.seed=47129
	for event: String in ["step","swing","bow","hit","crit","miss","guard","death","win","lose"]:
		var frames := 4200 if event in ["win","lose","death"] else 2600
		var bytes := PackedByteArray()
		bytes.resize(frames*2)
		for i in frames:
			var t := float(i)/22050.0
			var envelope := pow(1.0-float(i)/float(frames),2.8)
			var freq := 180.0 if event in ["step","death","lose","hit"] else 460.0
			if event in ["guard","crit"]:
				freq=920.0
			var noise := rng.randf_range(-1,1)
			var value := (sin(TAU*(freq*t-160.0*t*t))*.32+noise*.42)*envelope
			bytes.encode_s16(i*2,int(clampf(value,-1,1)*32767.0))
		var stream := AudioStreamWAV.new()
		stream.format=AudioStreamWAV.FORMAT_16_BITS
		stream.mix_rate=22050
		stream.data=bytes
		streams[event]=stream

func play_events(events: Array) -> void:
	if not enabled:
		return
	for event: String in events:
		if streams.has(event):
			var player := players[cursor]
			cursor=(cursor+1)%players.size()
			player.stream=streams[event]
			player.play()
