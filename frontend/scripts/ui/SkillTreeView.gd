extends Control

# UI Components
var graph_edit: GraphEdit
var book_grid: GridContainer
var mode_switch_btn: Button
var slot_bar: HBoxContainer

# State
var trees_data = [] # List of Tree Definitions
var tree_progress = {} # Map[tree_id][node_id] -> level
var owned_books = [] # List[tree_id]
var skill_slots = [] # List[skill_id]
var unlocked_skills = [] # List[skill_id]

# Local Cache
var node_def_map = {} # node_id -> node_def
var tree_def_map = {} # tree_id -> tree_def
var current_tree_id = "" # Currently viewing tree
var tree_layouts = {} # tree_id -> { node_id: Vector2 }

func _ready():
	_setup_ui()
	GameManager.skill_tree_data_received.connect(_on_data_received)
	GameManager.skill_tree_update.connect(_on_state_update)
	GameManager.skill_slot_assign_result.connect(_on_slot_assign_result)
	GameManager.request_skill_data()

func _setup_ui():
	var vbox = VBoxContainer.new()
	vbox.set_anchors_preset(Control.PRESET_FULL_RECT)
	add_child(vbox)

	var header = HBoxContainer.new()
	vbox.add_child(header)

	mode_switch_btn = Button.new()
	mode_switch_btn.text = "Back to Books"
	mode_switch_btn.visible = false
	mode_switch_btn.pressed.connect(_on_back_to_books)
	header.add_child(mode_switch_btn)

	var title = Label.new()
	title.text = "Skill Books"
	title.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	header.add_child(title)

	var content = MarginContainer.new()
	content.size_flags_vertical = Control.SIZE_EXPAND_FILL
	vbox.add_child(content)

	book_grid = GridContainer.new()
	book_grid.columns = 4
	content.add_child(book_grid)

	graph_edit = GraphEdit.new()
	graph_edit.visible = false
	graph_edit.right_disconnects = true
	content.add_child(graph_edit)

	slot_bar = HBoxContainer.new()
	slot_bar.custom_minimum_size.y = 60
	vbox.add_child(slot_bar)

	for i in range(4):
		var slot_btn = Button.new()
		slot_btn.name = "Slot%d" % i
		slot_btn.text = "Empty"
		slot_btn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		# Handle Right Click to Clear
		slot_btn.gui_input.connect(_on_slot_gui_input.bind(i))
		slot_bar.add_child(slot_btn)

func _on_data_received(trees, status):
	trees_data = trees
	tree_def_map.clear()
	node_def_map.clear()
	for t in trees:
		tree_def_map[t["id"]] = t
		for n in t.get("nodes", []):
			node_def_map[n["id"]] = n

	_update_state(status)
	_refresh_book_grid()
	_update_slot_bar()

func _on_state_update(status):
	_update_state(status)
	if current_tree_id:
		_render_tree(current_tree_id)
	_refresh_book_grid()
	_update_slot_bar()

func _update_state(status):
	if status.has("tree_progress"): tree_progress = status["tree_progress"]
	if status.has("owned_books"): owned_books = status["owned_books"]
	if status.has("skill_slots"): skill_slots = status["skill_slots"]
	if status.has("unlocked_skills"): unlocked_skills = status["unlocked_skills"]

func _refresh_book_grid():
	for c in book_grid.get_children():
		c.queue_free()

	for tree in trees_data:
		var btn = Button.new()
		btn.text = tree["name"]
		btn.custom_minimum_size = Vector2(150, 200)
		btn.pressed.connect(_on_book_selected.bind(tree["id"]))

		var is_owned = tree["id"] in owned_books
		if not is_owned:
			btn.modulate = Color(0.5, 0.5, 0.5, 0.5)
		else:
			btn.modulate = Color.WHITE

		book_grid.add_child(btn)

func _on_book_selected(tree_id):
	current_tree_id = tree_id
	book_grid.visible = false
	graph_edit.visible = true
	mode_switch_btn.visible = true

	_render_tree(tree_id)

func _on_back_to_books():
	# 退出前保存当前布局
	_save_current_layout()
	
	current_tree_id = ""
	graph_edit.visible = false
	book_grid.visible = true
	mode_switch_btn.visible = false

# 保存当前树的节点位置到缓存
func _save_current_layout():
	if not current_tree_id: return
	
	var layout = {}
	for child in graph_edit.get_children():
		if child is GraphNode:
			layout[child.name] = child.position_offset
	
	tree_layouts[current_tree_id] = layout

# --- 核心逻辑 ---
func _render_tree(tree_id):
	var tree = tree_def_map.get(tree_id)
	if not tree: return

	var tree_nodes = tree.get("nodes", [])

	# 1. 节点复用逻辑 (Node Reuse Logic)
	var existing_nodes = {}
	for child in graph_edit.get_children():
		if child is GraphNode:
			existing_nodes[child.name] = child
	
	var processed_ids = {} 
	var created_new_nodes = false # 标记是否创建了新节点
	
	# 获取缓存的位置（如果有）
	var cached_layout = tree_layouts.get(tree_id, {})

	for n in tree_nodes:
		var node_visual
		var node_id = n["id"]
		
		if existing_nodes.has(node_id):
			# 复用已存在的节点
			node_visual = existing_nodes[node_id]
		else:
			# 创建新节点
			var pos = Vector2.ZERO
			# 如果有缓存位置，使用缓存；否则使用 (0,0) 等待 arrange
			if cached_layout.has(node_id):
				pos = cached_layout[node_id]
			
			node_visual = _create_base_node(node_id, pos, n["name"])
			created_new_nodes = true
		
		# 更新内容
		_update_node_content(node_visual, n, tree_id)
		processed_ids[node_id] = true

	# 2. 清理废弃节点 (Cleanup)
	for node_name in existing_nodes:
		if not processed_ids.has(node_name):
			existing_nodes[node_name].queue_free()

	# 3. 重建连线 (Connections)
	graph_edit.clear_connections()
	# 如果有新节点，等待一帧以确保安全
	if created_new_nodes:
		await get_tree().process_frame 

	for n in tree_nodes:
		for pid in n.get("parent_ids", []):
			if graph_edit.has_node(pid) and graph_edit.has_node(n["id"]):
				graph_edit.connect_node(pid, 0, n["id"], 0)

	# 4. 自动整理 (Auto Arrange)
	# 触发条件：创建了新节点（说明是初次加载或结构变化）且 没有缓存位置
	if created_new_nodes and cached_layout.is_empty():
		# 再次等待一帧，确保连线已建立
		await get_tree().process_frame
		graph_edit.arrange_nodes()

# 辅助函数：创建基础节点框架
func _create_base_node(id, pos, title_text):
	var node = GraphNode.new()
	node.name = id 
	node.title = title_text
	node.position_offset = pos
	node.set_slot(0, true, 0, Color.WHITE, true, 0, Color.WHITE)
	node.size = Vector2(200, 100)
	
	var vbox = VBoxContainer.new()
	vbox.name = "ContentBox" 
	node.add_child(vbox)
	
	# 初始化内部控件结构（Label, UnlockBtn, AssignBtn）
	# 这样后续 _update_node_content 只需修改属性，不用重复创建
	var lbl = Label.new()
	lbl.name = "LevelLabel"
	vbox.add_child(lbl)
	
	var unlock_btn = Button.new()
	unlock_btn.name = "UnlockBtn"
	vbox.add_child(unlock_btn)
	
	var assign_btn = Button.new()
	assign_btn.name = "AssignBtn"
	assign_btn.text = "Assign Skill" # 预设文字撑开高度
	vbox.add_child(assign_btn)
	
	graph_edit.add_child(node)
	return node

# 辅助函数：更新节点内部内容
# 修复：不再 queue_free 子节点，而是复用它们，避免瞬间双倍节点撑大容器
func _update_node_content(node, n_def, tree_id):
	var vbox = node.get_node_or_null("ContentBox")
	if not vbox: return 
	
	# 获取现有控件
	var lbl = vbox.get_node_or_null("LevelLabel")
	var unlock_btn = vbox.get_node_or_null("UnlockBtn")
	var assign_btn = vbox.get_node_or_null("AssignBtn")
	
	# 安全检查：如果结构损坏（不应发生），则重建
	if not (lbl and unlock_btn and assign_btn):
		for c in vbox.get_children(): c.queue_free()
		lbl = Label.new(); lbl.name = "LevelLabel"; vbox.add_child(lbl)
		unlock_btn = Button.new(); unlock_btn.name = "UnlockBtn"; vbox.add_child(unlock_btn)
		assign_btn = Button.new(); assign_btn.name = "AssignBtn"; vbox.add_child(assign_btn)
		
	var current_lvl = 0
	if tree_progress.has(tree_id) and tree_progress[tree_id].has(n_def["id"]):
		current_lvl = tree_progress[tree_id][n_def["id"]]

	# 更新 Label
	lbl.text = "Lv %d/%d" % [current_lvl, int(n_def["max_level"])]

	# 更新 Unlock Button
	if current_lvl >= int(n_def["max_level"]):
		unlock_btn.text = "Maxed"
		unlock_btn.disabled = true
		# 解绑旧信号 (安全起见，虽然复用模式下通常需要 disconnect)
		if unlock_btn.is_connected("pressed", _on_unlock_click):
			unlock_btn.pressed.disconnect(_on_unlock_click)
	else:
		unlock_btn.text = "Unlock/Upgrade"
		unlock_btn.disabled = false
		# 确保只连接一次，或者使用 disconnect/connect 模式
		if unlock_btn.is_connected("pressed", _on_unlock_click):
			unlock_btn.pressed.disconnect(_on_unlock_click)
		unlock_btn.pressed.connect(_on_unlock_click.bind(n_def["id"]))

	# 更新 Assign Button (统一高度逻辑)
	var is_active_and_unlocked = (n_def.get("type") == "active") and (current_lvl > 0)
	
	if is_active_and_unlocked:
		assign_btn.modulate.a = 1.0
		assign_btn.disabled = false
		assign_btn.mouse_filter = Control.MOUSE_FILTER_STOP
		assign_btn.focus_mode = Control.FOCUS_ALL
		
		if assign_btn.is_connected("pressed", _on_assign_click):
			assign_btn.pressed.disconnect(_on_assign_click)
		assign_btn.pressed.connect(_on_assign_click.bind(n_def.get("unlock_skill_id", "")))
	else:
		# 隐藏（透明），禁用交互，但保留布局占位
		assign_btn.modulate.a = 0
		assign_btn.disabled = true
		assign_btn.mouse_filter = Control.MOUSE_FILTER_IGNORE
		assign_btn.focus_mode = Control.FOCUS_NONE
		
		if assign_btn.is_connected("pressed", _on_assign_click):
			assign_btn.pressed.disconnect(_on_assign_click)

# 新增：拆分出来的点击回调，方便复用时管理信号连接
func _on_unlock_click(node_id):
	GameManager.unlock_skill_node(node_id)

func _on_assign_click(skill_id):
	_on_assign_request(skill_id)

# --- Skill Assignment ---

var pending_skill_assign = ""

func _on_assign_request(skill_id):
	pending_skill_assign = skill_id
	print("Select a slot below to assign: ", skill_id)
	for i in range(slot_bar.get_child_count()):
		var btn = slot_bar.get_child(i)
		btn.text = "Assign Here?"
		if not btn.is_connected("pressed", _on_slot_assign_click):
			btn.pressed.connect(_on_slot_assign_click.bind(i))

func _on_slot_assign_click(slot_idx):
	if pending_skill_assign:
		GameManager.assign_skill_slot(slot_idx, pending_skill_assign)
		pending_skill_assign = ""

func _on_slot_gui_input(event: InputEvent, slot_idx: int):
	if event is InputEventMouseButton and event.pressed and event.button_index == MOUSE_BUTTON_RIGHT:
		GameManager.assign_skill_slot(slot_idx, "")

func _update_slot_bar():
	for i in range(4):
		if i < slot_bar.get_child_count():
			var btn = slot_bar.get_child(i)
			if btn.is_connected("pressed", _on_slot_assign_click):
				btn.pressed.disconnect(_on_slot_assign_click)

			var skill_id = "Empty"
			if i < skill_slots.size() and skill_slots[i]:
				skill_id = skill_slots[i]
			btn.text = "Slot %d: %s" % [i+1, skill_id]

func _on_slot_assign_result(result):
	if result["success"]:
		print("Skill assigned successfully.")
	else:
		print("Failed to assign skill: ", result.get("message"))