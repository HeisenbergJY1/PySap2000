import * as THREE from "./three.module.min.js";

const Z_AXIS = new THREE.Vector3(0, 0, 1);
const DEFAULT_COLORS = {
  background: "#f7f8fb",
  node: "#d92d20",
  frame: "#2563eb",
  area: "#60a5fa",
  restraint: "#16a34a",
  selected: "#f59e0b",
};

function toVector3(value) {
  return new THREE.Vector3(Number(value?.[0] || 0), Number(value?.[1] || 0), Number(value?.[2] || 0));
}

function finiteNumber(value, fallback = 0) {
  const number = Number(value);
  return Number.isFinite(number) ? number : fallback;
}

function safeId(value, fallback) {
  const id = String(value || "").trim();
  return id || fallback;
}

function entityKey(type, id) {
  return `${type}:${id}`;
}

function computeBounds(sceneData) {
  const bounds = sceneData?.bounds || {};
  const center = toVector3(bounds.center || [0, 0, 0]);
  const size = toVector3(bounds.size || [1, 1, 1]);
  const extent = Math.max(size.x, size.y, size.z, 1);
  return { center, size, extent };
}

function computeLocalAxes(start, end) {
  const axis = new THREE.Vector3().subVectors(end, start);
  const length = axis.length();
  if (length < 1e-10) {
    return {
      localX: new THREE.Vector3(1, 0, 0),
      localY: new THREE.Vector3(0, 1, 0),
      localZ: new THREE.Vector3(0, 0, 1),
    };
  }
  const localX = axis.multiplyScalar(1 / length);
  const up = Math.abs(localX.z) < 0.9 ? new THREE.Vector3(0, 0, 1) : new THREE.Vector3(1, 0, 0);
  const localY = new THREE.Vector3().crossVectors(up, localX).normalize();
  const localZ = new THREE.Vector3().crossVectors(localX, localY).normalize();
  return { localX, localY, localZ };
}

function fallbackProfile(extent) {
  const radius = Math.max(extent * 0.006, 0.04);
  const points = [];
  for (let index = 0; index < 12; index += 1) {
    const angle = (Math.PI * 2 * index) / 12;
    points.push([Math.cos(angle) * radius, Math.sin(angle) * radius]);
  }
  return points;
}

function profileShapes(frame, extent) {
  const profile = frame.profile || {};
  if (profile.kind === "nonprismatic") {
    return [{
      start: profile.start?.length ? profile.start : fallbackProfile(extent),
      end: profile.end?.length ? profile.end : fallbackProfile(extent),
    }];
  }
  if (profile.kind === "sd" && Array.isArray(profile.shapes) && profile.shapes.length) {
    return profile.shapes
      .filter((shape) => Array.isArray(shape.outer) && shape.outer.length >= 3)
      .map((shape) => ({ start: shape.outer, end: shape.outer }));
  }
  const outer = Array.isArray(profile.outer) && profile.outer.length >= 3 ? profile.outer : fallbackProfile(extent);
  return [{ start: outer, end: outer }];
}

function addExtrudedShape(buffers, frame, shape, extent) {
  const vertices = frame.vertices || [];
  const start = toVector3(vertices[0]);
  const end = toVector3(vertices[1]);
  if (start.distanceTo(end) < 1e-10) return;

  const startProfile = shape.start || fallbackProfile(extent);
  let endProfile = shape.end || startProfile;
  if (startProfile.length !== endProfile.length) {
    endProfile = startProfile;
  }
  if (startProfile.length < 3) return;

  const { localY, localZ } = computeLocalAxes(start, end);
  const baseIndex = buffers.positions.length / 3;

  for (const point of startProfile) {
    const y = finiteNumber(point[0]);
    const z = finiteNumber(point[1]);
    const vertex = start.clone().addScaledVector(localY, y).addScaledVector(localZ, z);
    buffers.positions.push(vertex.x, vertex.y, vertex.z);
  }
  for (const point of endProfile) {
    const y = finiteNumber(point[0]);
    const z = finiteNumber(point[1]);
    const vertex = end.clone().addScaledVector(localY, y).addScaledVector(localZ, z);
    buffers.positions.push(vertex.x, vertex.y, vertex.z);
  }

  const n = startProfile.length;
  const pushFace = (a, b, c) => {
    buffers.indices.push(baseIndex + a, baseIndex + b, baseIndex + c);
    buffers.faceMap.push({ type: "frame", id: frame.id, data: frame });
  };

  for (let index = 0; index < n; index += 1) {
    const next = (index + 1) % n;
    pushFace(index, index + n, next);
    pushFace(next, index + n, next + n);
  }
  for (let index = 1; index < n - 1; index += 1) {
    pushFace(0, index + 1, index);
    pushFace(n, n + index, n + index + 1);
  }
}

function createButton(label, pressed, onClick) {
  const button = document.createElement("button");
  button.type = "button";
  button.textContent = label;
  button.setAttribute("aria-pressed", pressed ? "true" : "false");
  button.addEventListener("click", onClick);
  return button;
}

function createLayerToggle(label, checked, onChange) {
  const item = document.createElement("label");
  item.className = "ps2k-layer";
  const checkbox = document.createElement("input");
  checkbox.type = "checkbox";
  checkbox.checked = checked;
  checkbox.addEventListener("change", () => onChange(checkbox.checked));
  const text = document.createElement("span");
  text.textContent = label;
  item.append(checkbox, text);
  return item;
}

class PySap2000Viewer {
  constructor(container, sceneData, options = {}) {
    this.container = typeof container === "string" ? document.querySelector(container) : container;
    if (!this.container) {
      throw new Error("Viewer container was not found.");
    }
    this.data = sceneData || {};
    this.options = options;
    this.styles = { ...DEFAULT_COLORS, ...(this.data.styles || {}) };
    this.bounds = computeBounds(this.data);
    this.entities = new Map();
    this.pickMaps = new WeakMap();
    this.mode = options.mode || this.data.viewer?.defaultMode || this.data.mode || "wireframe";
    this.layers = {
      nodes: true,
      frames: true,
      areas: true,
      restraints: true,
      ...(this.data.viewer?.layers || {}),
      ...(options.layers || {}),
    };
    this.pointerStart = null;
    this.pointerMoved = false;
    this.target = this.bounds.center.clone();

    this.createShell();
    this.createThreeScene();
    this.createToolbar();
    this.createPanel();
    this.buildModel();
    this.installEvents();
    this.fitCamera();
    this.updateVisibility();
    this.animate();
  }

  createShell() {
    injectStyles();
    this.container.innerHTML = "";
    this.root = document.createElement("div");
    this.root.className = "ps2k-viewer";
    this.canvasHost = document.createElement("div");
    this.canvasHost.className = "ps2k-canvas-host";
    this.root.append(this.canvasHost);
    this.container.append(this.root);
  }

  createThreeScene() {
    this.scene = new THREE.Scene();
    this.scene.background = new THREE.Color(this.styles.background);
    this.camera = new THREE.PerspectiveCamera(45, 1, 0.01, 1000000);
    this.camera.up.copy(Z_AXIS);

    this.renderer = new THREE.WebGLRenderer({ antialias: true, alpha: false });
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    this.renderer.setClearColor(this.styles.background, 1);
    if ("outputColorSpace" in this.renderer) {
      this.renderer.outputColorSpace = THREE.SRGBColorSpace;
    }
    this.canvasHost.append(this.renderer.domElement);

    const ambient = new THREE.AmbientLight(0xffffff, 0.72);
    const key = new THREE.DirectionalLight(0xffffff, 0.75);
    key.position.set(1, -1.5, 2.5);
    const fill = new THREE.DirectionalLight(0xffffff, 0.35);
    fill.position.set(-2, 1, 1.2);
    this.scene.add(ambient, key, fill);

    this.groups = {
      nodes: new THREE.Group(),
      frameLines: new THREE.Group(),
      frameSolids: new THREE.Group(),
      areas: new THREE.Group(),
      restraints: new THREE.Group(),
      helpers: new THREE.Group(),
      selection: new THREE.Group(),
    };
    Object.values(this.groups).forEach((group) => this.scene.add(group));

    const grid = new THREE.GridHelper(this.bounds.extent * 1.5, 12, 0xcbd5e1, 0xe2e8f0);
    grid.rotation.x = Math.PI / 2;
    const axes = new THREE.AxesHelper(this.bounds.extent * 0.2);
    this.groups.helpers.add(grid, axes);
  }

  createToolbar() {
    this.toolbar = document.createElement("div");
    this.toolbar.className = "ps2k-toolbar";

    this.modeButtons = {
      wireframe: createButton("Wire", this.mode !== "solid", () => this.setMode("wireframe")),
      solid: createButton("Solid", this.mode === "solid", () => this.setMode("solid")),
    };
    const modeGroup = document.createElement("div");
    modeGroup.className = "ps2k-segment";
    modeGroup.append(this.modeButtons.wireframe, this.modeButtons.solid);

    const layerGroup = document.createElement("div");
    layerGroup.className = "ps2k-layers";
    layerGroup.append(
      createLayerToggle("Nodes", this.layers.nodes, (checked) => this.setLayer("nodes", checked)),
      createLayerToggle("Frames", this.layers.frames, (checked) => this.setLayer("frames", checked)),
      createLayerToggle("Areas", this.layers.areas, (checked) => this.setLayer("areas", checked)),
      createLayerToggle("Supports", this.layers.restraints, (checked) => this.setLayer("restraints", checked)),
    );

    const fitButton = createButton("Fit", false, () => this.fitCamera());
    this.toolbar.append(modeGroup, layerGroup, fitButton);
    this.root.append(this.toolbar);
  }

  createPanel() {
    this.panel = document.createElement("aside");
    this.panel.className = "ps2k-panel";
    this.panelTitle = document.createElement("h2");
    this.panelBody = document.createElement("dl");
    this.panelTitle.textContent = "Selection";
    this.panelBody.innerHTML = "<dt>Status</dt><dd>None</dd>";
    this.panel.append(this.panelTitle, this.panelBody);
    this.root.append(this.panel);
  }

  buildModel() {
    this.buildNodes();
    this.buildFrameLines();
    this.buildFrameSolids();
    this.buildAreas();
    this.buildRestraints();
  }

  register(type, id, data) {
    this.entities.set(entityKey(type, id), { type, id, data });
  }

  buildNodes() {
    const nodes = Array.isArray(this.data.nodes) ? this.data.nodes : [];
    if (!nodes.length) return;

    const positions = [];
    const pointMap = [];
    nodes.forEach((node, index) => {
      const id = safeId(node.id, `node-${index + 1}`);
      const position = toVector3(node.position);
      positions.push(position.x, position.y, position.z);
      pointMap.push({ type: "node", id, data: { ...node, id } });
      this.register("node", id, { ...node, id });
    });

    const geometry = new THREE.BufferGeometry();
    geometry.setAttribute("position", new THREE.Float32BufferAttribute(positions, 3));
    const material = new THREE.PointsMaterial({
      color: this.styles.node,
      size: Math.max(this.bounds.extent * 0.012, 0.05),
      sizeAttenuation: true,
    });
    const points = new THREE.Points(geometry, material);
    this.pickMaps.set(points, (hit) => pointMap[hit.index]);
    this.nodePoints = points;
    this.groups.nodes.add(points);
  }

  buildFrameLines() {
    const frames = Array.isArray(this.data.frames) ? this.data.frames : [];
    const positions = [];
    const segmentMap = [];
    frames.forEach((frame, index) => {
      const id = safeId(frame.id, `frame-${index + 1}`);
      const vertices = frame.vertices || [];
      if (vertices.length < 2) return;
      const start = toVector3(vertices[0]);
      const end = toVector3(vertices[1]);
      positions.push(start.x, start.y, start.z, end.x, end.y, end.z);
      const data = { ...frame, id };
      segmentMap.push({ type: "frame", id, data });
      this.register("frame", id, data);
    });
    if (!positions.length) return;

    const geometry = new THREE.BufferGeometry();
    geometry.setAttribute("position", new THREE.Float32BufferAttribute(positions, 3));
    const material = new THREE.LineBasicMaterial({ color: this.styles.frame, linewidth: 2 });
    const lines = new THREE.LineSegments(geometry, material);
    this.pickMaps.set(lines, (hit) => {
      const raw = Number.isFinite(hit.index) ? hit.index : 0;
      return segmentMap[raw] || segmentMap[Math.floor(raw / 2)] || null;
    });
    this.frameLines = lines;
    this.groups.frameLines.add(lines);
  }

  buildFrameSolids() {
    const frames = Array.isArray(this.data.frames) ? this.data.frames : [];
    const buffers = { positions: [], indices: [], faceMap: [] };
    frames.forEach((frame, index) => {
      const id = safeId(frame.id, `frame-${index + 1}`);
      const data = { ...frame, id };
      profileShapes(data, this.bounds.extent).forEach((shape) => addExtrudedShape(buffers, data, shape, this.bounds.extent));
    });
    if (!buffers.positions.length || !buffers.indices.length) return;

    const geometry = new THREE.BufferGeometry();
    geometry.setAttribute("position", new THREE.Float32BufferAttribute(buffers.positions, 3));
    geometry.setIndex(buffers.indices);
    geometry.computeVertexNormals();
    const material = new THREE.MeshStandardMaterial({
      color: this.styles.frame,
      roughness: 0.82,
      metalness: 0.02,
      side: THREE.DoubleSide,
    });
    const mesh = new THREE.Mesh(geometry, material);
    this.pickMaps.set(mesh, (hit) => buffers.faceMap[hit.faceIndex] || null);
    this.frameSolids = mesh;
    this.groups.frameSolids.add(mesh);
  }

  buildAreas() {
    const areas = Array.isArray(this.data.areas) ? this.data.areas : [];
    const positions = [];
    const indices = [];
    const faceMap = [];
    areas.forEach((area, areaIndex) => {
      const id = safeId(area.id, `area-${areaIndex + 1}`);
      const vertices = Array.isArray(area.vertices) ? area.vertices : [];
      if (vertices.length < 3) return;
      const baseIndex = positions.length / 3;
      vertices.forEach((vertex) => {
        const point = toVector3(vertex);
        positions.push(point.x, point.y, point.z);
      });
      for (let index = 1; index < vertices.length - 1; index += 1) {
        indices.push(baseIndex, baseIndex + index, baseIndex + index + 1);
        faceMap.push({ type: "area", id, data: { ...area, id } });
      }
      this.register("area", id, { ...area, id });
    });
    if (!positions.length || !indices.length) return;

    const geometry = new THREE.BufferGeometry();
    geometry.setAttribute("position", new THREE.Float32BufferAttribute(positions, 3));
    geometry.setIndex(indices);
    geometry.computeVertexNormals();
    const material = new THREE.MeshStandardMaterial({
      color: this.styles.area,
      opacity: 0.28,
      transparent: true,
      roughness: 0.9,
      side: THREE.DoubleSide,
    });
    const mesh = new THREE.Mesh(geometry, material);
    this.pickMaps.set(mesh, (hit) => faceMap[hit.faceIndex] || null);
    this.areaMesh = mesh;
    this.groups.areas.add(mesh);
  }

  buildRestraints() {
    const restraints = Array.isArray(this.data.restraints) ? this.data.restraints : [];
    const positions = [];
    const segmentMap = [];
    const size = Math.max(this.bounds.extent * 0.025, 0.05);
    const pushSegment = (a, b, restraint) => {
      positions.push(a.x, a.y, a.z, b.x, b.y, b.z);
      segmentMap.push({ type: "restraint", id: restraint.node, data: restraint });
    };

    restraints.forEach((restraint, index) => {
      const data = { ...restraint, node: safeId(restraint.node, `restraint-${index + 1}`) };
      const center = toVector3(data.position);
      if (data.kind === "fixed") {
        pushSegment(center.clone().add(new THREE.Vector3(-size, 0, 0)), center.clone().add(new THREE.Vector3(size, 0, 0)), data);
        pushSegment(center.clone().add(new THREE.Vector3(0, -size, 0)), center.clone().add(new THREE.Vector3(0, size, 0)), data);
        pushSegment(center.clone().add(new THREE.Vector3(0, 0, -size)), center.clone().add(new THREE.Vector3(0, 0, size)), data);
      } else {
        const half = size * 0.8;
        const corners = [
          center.clone().add(new THREE.Vector3(-half, -half, 0)),
          center.clone().add(new THREE.Vector3(half, -half, 0)),
          center.clone().add(new THREE.Vector3(half, half, 0)),
          center.clone().add(new THREE.Vector3(-half, half, 0)),
        ];
        for (let item = 0; item < corners.length; item += 1) {
          pushSegment(corners[item], corners[(item + 1) % corners.length], data);
        }
      }
      this.register("restraint", data.node, data);
    });
    if (!positions.length) return;

    const geometry = new THREE.BufferGeometry();
    geometry.setAttribute("position", new THREE.Float32BufferAttribute(positions, 3));
    const material = new THREE.LineBasicMaterial({ color: this.styles.restraint, linewidth: 2 });
    const lines = new THREE.LineSegments(geometry, material);
    this.pickMaps.set(lines, (hit) => {
      const raw = Number.isFinite(hit.index) ? hit.index : 0;
      return segmentMap[raw] || segmentMap[Math.floor(raw / 2)] || null;
    });
    this.restraintLines = lines;
    this.groups.restraints.add(lines);
  }

  installEvents() {
    this.raycaster = new THREE.Raycaster();
    this.raycaster.params.Line.threshold = Math.max(this.bounds.extent * 0.01, 0.04);
    this.raycaster.params.Points.threshold = Math.max(this.bounds.extent * 0.016, 0.06);
    this.pointer = new THREE.Vector2();

    this.renderer.domElement.addEventListener("pointerdown", (event) => this.onPointerDown(event));
    window.addEventListener("pointermove", (event) => this.onPointerMove(event));
    window.addEventListener("pointerup", (event) => this.onPointerUp(event));
    this.renderer.domElement.addEventListener("wheel", (event) => this.onWheel(event), { passive: false });
    this.renderer.domElement.addEventListener("contextmenu", (event) => event.preventDefault());

    this.resizeObserver = new ResizeObserver(() => this.resize());
    this.resizeObserver.observe(this.container);
    window.addEventListener("resize", () => this.resize());
    this.resize();
  }

  onPointerDown(event) {
    this.pointerStart = {
      button: event.button,
      x: event.clientX,
      y: event.clientY,
      camera: this.camera.position.clone(),
      target: this.target.clone(),
    };
    this.pointerMoved = false;
    this.renderer.domElement.setPointerCapture?.(event.pointerId);
  }

  onPointerMove(event) {
    if (!this.pointerStart) return;
    const dx = event.clientX - this.pointerStart.x;
    const dy = event.clientY - this.pointerStart.y;
    if (Math.abs(dx) + Math.abs(dy) > 4) this.pointerMoved = true;
    if (event.buttons === 2 || event.shiftKey) {
      this.pan(dx, dy);
    } else {
      this.orbit(dx, dy);
    }
  }

  onPointerUp(event) {
    if (!this.pointerStart) return;
    const shouldPick = !this.pointerMoved && event.button === 0;
    this.pointerStart = null;
    this.renderer.domElement.releasePointerCapture?.(event.pointerId);
    if (shouldPick) this.pick(event);
  }

  onWheel(event) {
    event.preventDefault();
    const scale = event.deltaY > 0 ? 1.12 : 0.88;
    const offset = new THREE.Vector3().subVectors(this.camera.position, this.target).multiplyScalar(scale);
    const minDistance = Math.max(this.bounds.extent * 0.02, 0.01);
    const maxDistance = this.bounds.extent * 80;
    const distance = THREE.MathUtils.clamp(offset.length(), minDistance, maxDistance);
    offset.setLength(distance);
    this.camera.position.copy(this.target).add(offset);
    this.camera.lookAt(this.target);
  }

  orbit(dx, dy) {
    const start = this.pointerStart;
    const offset = new THREE.Vector3().subVectors(start.camera, start.target);
    offset.applyAxisAngle(Z_AXIS, -dx * 0.006);
    const right = new THREE.Vector3().crossVectors(offset, Z_AXIS).normalize();
    if (right.lengthSq() > 1e-8) {
      offset.applyAxisAngle(right, -dy * 0.004);
    }
    this.camera.position.copy(start.target).add(offset);
    this.target.copy(start.target);
    this.camera.up.copy(Z_AXIS);
    this.camera.lookAt(this.target);
  }

  pan(dx, dy) {
    const start = this.pointerStart;
    const distance = start.camera.distanceTo(start.target);
    const scale = Math.max(distance * 0.0015, 0.001);
    const direction = new THREE.Vector3();
    this.camera.getWorldDirection(direction);
    const right = new THREE.Vector3().crossVectors(direction, this.camera.up).normalize();
    const up = new THREE.Vector3().crossVectors(right, direction).normalize();
    const delta = right.multiplyScalar(-dx * scale).add(up.multiplyScalar(dy * scale));
    this.camera.position.copy(start.camera).add(delta);
    this.target.copy(start.target).add(delta);
    this.camera.lookAt(this.target);
  }

  pick(event) {
    const rect = this.renderer.domElement.getBoundingClientRect();
    this.pointer.x = ((event.clientX - rect.left) / rect.width) * 2 - 1;
    this.pointer.y = -(((event.clientY - rect.top) / rect.height) * 2 - 1);
    this.raycaster.setFromCamera(this.pointer, this.camera);

    const objects = [
      this.nodePoints,
      this.frameSolids,
      this.frameLines,
      this.areaMesh,
      this.restraintLines,
    ].filter((object) => object && object.visible && object.parent?.visible !== false);

    const hits = this.raycaster.intersectObjects(objects, false);
    for (const hit of hits) {
      const resolver = this.pickMaps.get(hit.object);
      const selection = resolver ? resolver(hit) : null;
      if (selection) {
        this.select(selection);
        return;
      }
    }
    this.select(null);
  }

  select(selection) {
    this.groups.selection.clear();
    this.selected = selection;
    if (!selection) {
      this.panelTitle.textContent = "Selection";
      this.panelBody.innerHTML = "<dt>Status</dt><dd>None</dd>";
      return;
    }

    this.panelTitle.textContent = `${selection.type}: ${selection.id}`;
    this.panelBody.innerHTML = "";
    Object.entries(selection.data || {}).forEach(([key, value]) => {
      if (Array.isArray(value) || value == null || typeof value === "object") return;
      const term = document.createElement("dt");
      const detail = document.createElement("dd");
      term.textContent = key;
      detail.textContent = String(value);
      this.panelBody.append(term, detail);
    });

    if (selection.type === "frame") {
      const vertices = selection.data.vertices || [];
      if (vertices.length >= 2) {
        const start = toVector3(vertices[0]);
        const end = toVector3(vertices[1]);
        const geometry = new THREE.BufferGeometry().setFromPoints([start, end]);
        const material = new THREE.LineBasicMaterial({ color: this.styles.selected, linewidth: 4 });
        this.groups.selection.add(new THREE.Line(geometry, material));
      }
    } else if (selection.type === "node") {
      const center = toVector3(selection.data.position);
      const geometry = new THREE.SphereGeometry(Math.max(this.bounds.extent * 0.018, 0.06), 16, 12);
      const material = new THREE.MeshBasicMaterial({ color: this.styles.selected });
      const marker = new THREE.Mesh(geometry, material);
      marker.position.copy(center);
      this.groups.selection.add(marker);
    } else if (selection.type === "area") {
      const points = (selection.data.vertices || []).map(toVector3);
      if (points.length >= 3) {
        points.push(points[0].clone());
        const geometry = new THREE.BufferGeometry().setFromPoints(points);
        const material = new THREE.LineBasicMaterial({ color: this.styles.selected, linewidth: 3 });
        this.groups.selection.add(new THREE.Line(geometry, material));
      }
    }
  }

  setMode(mode) {
    this.mode = mode === "solid" ? "solid" : "wireframe";
    this.updateVisibility();
  }

  setLayer(layer, visible) {
    this.layers[layer] = visible;
    this.updateVisibility();
  }

  updateVisibility() {
    this.groups.nodes.visible = Boolean(this.layers.nodes);
    this.groups.areas.visible = Boolean(this.layers.areas);
    this.groups.restraints.visible = Boolean(this.layers.restraints);
    this.groups.frameLines.visible = Boolean(this.layers.frames) && this.mode !== "solid";
    this.groups.frameSolids.visible = Boolean(this.layers.frames) && this.mode === "solid" && Boolean(this.frameSolids);
    if (this.mode === "solid" && !this.frameSolids) {
      this.groups.frameLines.visible = Boolean(this.layers.frames);
    }
    if (this.modeButtons) {
      this.modeButtons.wireframe.setAttribute("aria-pressed", this.mode === "wireframe" ? "true" : "false");
      this.modeButtons.solid.setAttribute("aria-pressed", this.mode === "solid" ? "true" : "false");
    }
  }

  fitCamera() {
    const radius = Math.max(this.bounds.extent * 0.5, 1);
    const distance = radius / Math.tan(THREE.MathUtils.degToRad(this.camera.fov * 0.5)) * 1.45;
    const direction = new THREE.Vector3(1.2, -1.4, 0.9).normalize();
    this.target.copy(this.bounds.center);
    this.camera.near = Math.max(distance / 1000, 0.001);
    this.camera.far = Math.max(distance * 1000, this.bounds.extent * 100);
    this.camera.position.copy(this.target).addScaledVector(direction, distance);
    this.camera.up.copy(Z_AXIS);
    this.camera.lookAt(this.target);
    this.camera.updateProjectionMatrix();
  }

  resize() {
    const width = Math.max(this.container.clientWidth || 1, 1);
    const height = Math.max(this.container.clientHeight || 1, 1);
    this.camera.aspect = width / height;
    this.camera.updateProjectionMatrix();
    this.renderer.setSize(width, height, false);
  }

  animate() {
    this.animationFrame = requestAnimationFrame(() => this.animate());
    this.renderer.render(this.scene, this.camera);
  }

  destroy() {
    cancelAnimationFrame(this.animationFrame);
    this.resizeObserver?.disconnect();
    this.renderer.dispose();
    this.container.innerHTML = "";
  }
}

function injectStyles() {
  if (document.getElementById("ps2k-viewer-styles")) return;
  const style = document.createElement("style");
  style.id = "ps2k-viewer-styles";
  style.textContent = `
.ps2k-viewer{position:relative;width:100%;height:100%;overflow:hidden;background:#f7f8fb;color:#0f172a;font:13px/1.4 Arial,sans-serif}
.ps2k-canvas-host,.ps2k-canvas-host canvas{position:absolute;inset:0;width:100%;height:100%;display:block}
.ps2k-toolbar{position:absolute;left:12px;top:12px;display:flex;align-items:center;gap:8px;padding:8px;background:rgba(255,255,255,.92);border:1px solid rgba(15,23,42,.12);box-shadow:0 8px 24px rgba(15,23,42,.12);backdrop-filter:blur(10px);z-index:2}
.ps2k-segment{display:flex;border:1px solid rgba(15,23,42,.16)}
.ps2k-toolbar button{height:30px;border:0;border-left:1px solid rgba(15,23,42,.16);background:#fff;color:#0f172a;padding:0 10px;cursor:pointer;font:inherit}
.ps2k-toolbar button:first-child{border-left:0}
.ps2k-toolbar button[aria-pressed=true]{background:#1d4ed8;color:#fff}
.ps2k-layers{display:flex;align-items:center;gap:8px}
.ps2k-layer{display:flex;align-items:center;gap:4px;white-space:nowrap;color:#334155}
.ps2k-layer input{accent-color:#1d4ed8}
.ps2k-panel{position:absolute;right:12px;top:12px;width:min(260px,calc(100% - 24px));max-height:calc(100% - 24px);overflow:auto;padding:12px;background:rgba(255,255,255,.92);border:1px solid rgba(15,23,42,.12);box-shadow:0 8px 24px rgba(15,23,42,.12);backdrop-filter:blur(10px);z-index:2}
.ps2k-panel h2{margin:0 0 10px;font-size:14px;line-height:1.2;font-weight:700;color:#0f172a}
.ps2k-panel dl{display:grid;grid-template-columns:minmax(72px,auto) 1fr;gap:6px 10px;margin:0}
.ps2k-panel dt{color:#64748b;overflow:hidden;text-overflow:ellipsis}
.ps2k-panel dd{margin:0;color:#0f172a;overflow:hidden;text-overflow:ellipsis}
@media (max-width:720px){.ps2k-toolbar{right:12px;flex-wrap:wrap}.ps2k-panel{left:12px;right:12px;top:auto;bottom:12px;width:auto;max-height:34%}}
`;
  document.head.append(style);
}

async function loadSceneData(root) {
  const inline = document.getElementById("scene-data");
  if (inline?.textContent?.trim()) {
    return JSON.parse(inline.textContent);
  }
  const url = root?.dataset?.sceneUrl;
  if (!url) {
    throw new Error("No scene data found.");
  }
  const response = await fetch(url);
  if (!response.ok) {
    throw new Error(`Unable to load scene data: ${response.status}`);
  }
  return response.json();
}

async function autoMountFromDocument() {
  const root = document.getElementById("viewer-root");
  if (!root || root.__pysap2000Viewer) return;
  try {
    const sceneData = await loadSceneData(root);
    root.__pysap2000Viewer = mountPySap2000Viewer(root, sceneData);
  } catch (error) {
    root.textContent = error instanceof Error ? error.message : String(error);
  }
}

export function mountPySap2000Viewer(container, sceneData, options = {}) {
  return new PySap2000Viewer(container, sceneData, options);
}

export { PySap2000Viewer };

window.PySap2000Viewer = {
  Viewer: PySap2000Viewer,
  mount: mountPySap2000Viewer,
};

if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", autoMountFromDocument, { once: true });
} else {
  autoMountFromDocument();
}
