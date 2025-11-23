(function() {
    'use strict';

    console.log("🧠 Dev Assistant Loading...");

    // ===== Persistent state =====
    let selections = JSON.parse(localStorage.getItem("dev_requirements") || "[]");
    let referenceComponents = JSON.parse(localStorage.getItem("dev_reference_components") || "{}");
    let activeInputBox = null;
    let toolbar = null;
    let globalFeatureRequest = localStorage.getItem("dev_global_feature_request") || "";
    let globalFeatureDetails = localStorage.getItem("dev_global_feature_details") || "";
    let activeModal = null;

    // ===== Reference Navigation State =====
    let isNavigatingForReferences = false;
    let navigationReferences = new Map(); // Use Map to store references with descriptions
    let editingRequirementIndex = null; // Track which requirement is being edited
    let selectedReferences = new Map(); // Define selectedReferences at the top level

    // ===== Click Debouncing =====
    let lastClickTime = 0;
    let isProcessingClick = false;
    const CLICK_DELAY = 300; // ms delay between button clicks

    // ===== Core Utilities =====
    function getReactComponentName(node) {
        if (!node) return "Unknown";

        // Try to get React component name first
        for (const k in node) {
            if (k.startsWith("__reactFiber$") || k.startsWith("__reactInternalInstance$")) {
                let fiber = node[k];
                while (fiber) {
                    if (fiber.type && fiber.type.name) return fiber.type.name;
                    if (fiber.elementType && fiber.elementType.name) return fiber.elementType.name;
                    fiber = fiber.return;
                }
            }
        }

        // Fallback to DOM-based detection
        let current = node;
        let depth = 0;
        while (current && current.nodeType === 1 && depth < 5) {
            const dataComponent = current.getAttribute("data-component");
            if (dataComponent) return dataComponent;

            const className = current.className;
            if (className && typeof className === 'string') {
                const componentClass = className.split(' ').find(cls =>
                    cls.includes('component') || cls.includes('Component') ||
                    cls.includes('container') || cls.includes('Container') ||
                    cls.includes('page') || cls.includes('Page') ||
                    cls.includes('section') || cls.includes('Section')
                );
                if (componentClass) return componentClass;
            }

            const id = current.id;
            if (id) return id;

            const tagName = current.tagName?.toLowerCase();
            const textContent = current.textContent?.trim();
            if (tagName && textContent && textContent.length > 0) {
                if (['h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'button', 'a'].includes(tagName)) {
                    return `${tagName}-${textContent.substring(0, 15).replace(/\s+/g, '-')}`;
                }
            }

            current = current.parentElement;
            depth++;
        }

        return node.tagName?.toLowerCase() || "element";
    }

    function getEnhancedDomPath(el) {
        if (!el) return "";
        const stack = [];
        let current = el;

        while (current && current.nodeType === 1) {
            let selector = current.tagName.toLowerCase();

            if (current.id) {
                selector += `#${current.id}`;
                stack.unshift(selector);
                break;
            }

            const className = current.className;
            if (className && typeof className === 'string') {
                const validClasses = className.split(/\s+/).filter(c =>
                    c && c.length > 2
                ).slice(0, 2);
                if (validClasses.length > 0) {
                    selector += `.${validClasses.join('.')}`;
                }
            }

            stack.unshift(selector);
            current = current.parentElement;

            if (stack.length >= 5) break;
        }

        return stack.join(" > ");
    }

    function highlightElement(el) {
        if (!el) return;

        const rect = el.getBoundingClientRect();
        const box = document.createElement("div");
        Object.assign(box.style, {
            position: "fixed",
            left: rect.left + "px",
            top: rect.top + "px",
            width: rect.width + "px",
            height: rect.height + "px",
            border: "3px solid #00ff00",
            borderRadius: "4px",
            pointerEvents: "none",
            zIndex: 999998,
            backgroundColor: "rgba(0, 255, 0, 0.1)",
            boxShadow: "0 0 0 9999px rgba(0, 0, 0, 0.2)"
        });
        document.body.appendChild(box);
        setTimeout(() => {
            if (box.parentNode) {
                box.parentNode.removeChild(box);
            }
        }, 1500);
        return box;
    }

    function getElementTextContent(el) {
        if (!el) return "";
        const text = el.textContent?.trim() || "";
        if (text) return text.substring(0, 100);
        return "No text content";
    }

    function getComponentDetails(node) {
        if (!node) return {};
        return {
            name: getReactComponentName(node),
            domPath: getEnhancedDomPath(node),
            textContent: getElementTextContent(node),
            tagName: node.tagName?.toLowerCase(),
            className: node.className,
            id: node.id,
            rect: node.getBoundingClientRect() ? {
                width: Math.round(node.getBoundingClientRect().width),
                height: Math.round(node.getBoundingClientRect().height)
            } : null,
            timestamp: new Date().toISOString()
        };
    }

    function getBestComponentForClick(node) {
        if (!node) return null;

        let current = node;
        let bestComponent = null;
        let depth = 0;

        while (current && current.nodeType === 1 && depth < 8) {
            const componentName = getReactComponentName(current);
            if (componentName && componentName !== 'Unknown') {
                bestComponent = {
                    node: current,
                    name: componentName,
                    domPath: getEnhancedDomPath(current),
                    details: getComponentDetails(current)
                };
                break;
            }
            current = current.parentElement;
            depth++;
        }

        return bestComponent;
    }

    const saveSelections = () => {
        const dataToSave = {
            feature_request: globalFeatureRequest,
            feature_details: globalFeatureDetails,
            requirements: selections,
            referenceComponents: referenceComponents,
        };
        localStorage.setItem("dev_requirements", JSON.stringify(dataToSave, null, 2));
        console.log("✅ Saved requirements:", selections.length);
    };

    const saveReferenceComponents = () => {
        localStorage.setItem("dev_reference_components", JSON.stringify(referenceComponents));
    };

    function loadSelections() {
        try {
            const saved = localStorage.getItem("dev_requirements");
            if (saved) {
                const parsed = JSON.parse(saved);
                selections = Array.isArray(parsed.requirements) ? parsed.requirements : [];
                globalFeatureRequest = parsed.feature_request || globalFeatureRequest;
                globalFeatureDetails = parsed.feature_details || globalFeatureDetails;
            }
        } catch (e) {
            console.error("Error loading selections:", e);
            selections = [];
        }
    }

    loadSelections();

    const clearSelections = () => {
        selections = [];
        referenceComponents = {};
        globalFeatureRequest = "";
        globalFeatureDetails = "";
        saveSelections();
        saveReferenceComponents();
        localStorage.removeItem("dev_global_feature_request");
        localStorage.removeItem("dev_global_feature_details");
        updateCount();
    };

    function showNotification(message, type = "info") {
        const colors = {
            info: "#00e0ff",
            success: "#00ff88",
            warning: "#ffaa00",
            error: "#ff4444"
        };

        const notification = document.createElement("div");
        Object.assign(notification.style, {
            position: "fixed",
            top: "20px",
            right: "20px",
            background: colors[type] || colors.info,
            color: "#000",
            padding: "12px 16px",
            borderRadius: "6px",
            zIndex: 1000003,
            fontFamily: "system-ui, sans-serif",
            fontSize: "14px",
            fontWeight: "bold",
            boxShadow: "0 4px 12px rgba(0,0,0,0.3)",
            border: "1px solid rgba(255,255,255,0.3)"
        });
        notification.textContent = message;
        document.body.appendChild(notification);
        setTimeout(() => {
            if (notification.parentNode) {
                notification.parentNode.removeChild(notification);
            }
        }, 3000);
    }

    // ===== Auto-save reference descriptions =====
    function saveReferenceDescriptions(box) {
        if (!box) return;

        // Get the current references based on navigation mode
        const currentReferences = isNavigatingForReferences ? navigationReferences : selectedReferences;

        // Convert to array first to avoid Map iteration issues
        const referencesArray = Array.from(currentReferences.entries());

        referencesArray.forEach(([refName, refData]) => {
            const descTextarea = box.querySelector(`.reference-description[data-ref="${refName}"]`);
            if (descTextarea) {
                const description = descTextarea.value.trim();
                if (description) {
                    refData.description = description;
                }
            }
        });
    }

    // ===== Add App component reference for new components =====
    function addAppComponentReference() {
        if (!selectedReferences.has('App')) {
            selectedReferences.set('App', {
                description: 'Please follow same way to implement',
                componentDetails: {
                    name: 'App',
                    type: 'main',
                    description: 'Main application component'
                },
                timestamp: new Date().toISOString()
            });
            console.log("✅ Added App component reference for new component");
        }
    }

    // ===== Debounced Click Handler =====
    function debouncedClick(handler) {
        return function(e) {
            const now = Date.now();
            if (now - lastClickTime < CLICK_DELAY || isProcessingClick) {
                e.preventDefault();
                e.stopPropagation();
                return;
            }

            lastClickTime = now;
            isProcessingClick = true;

            try {
                handler.call(this, e);
            } finally {
                setTimeout(() => {
                    isProcessingClick = false;
                }, CLICK_DELAY);
            }
        };
    }

    // ===== Unified Popup =====
    function showUnifiedPopup(x, y, target, componentName, domPath, isNewComponent = false, editIndex = null) {
        // Close any existing popup
        if (activeInputBox) {
            activeInputBox.remove();
            activeInputBox = null;
        }

        // Set editing state
        editingRequirementIndex = editIndex;
        const isEditing = editIndex !== null;
        const existingRequirement = isEditing ? selections[editIndex] : null;

        // Ensure popup stays within viewport
        const popupWidth = 650;
        const popupHeight = 700;
        const adjustedX = Math.max(10, Math.min(x, window.innerWidth - popupWidth - 10));
        const adjustedY = Math.max(10, Math.min(y, window.innerHeight - popupHeight - 10));

        const isReference = referenceComponents[componentName];
        const elementText = getElementTextContent(target);
        const componentDetails = getComponentDetails(target);

        const box = document.createElement("div");
        box.className = "dev-unified-popup";
        Object.assign(box.style, {
            position: "fixed",
            left: `${adjustedX}px`,
            top: `${adjustedY}px`,
            background: "rgba(25, 25, 35, 0.98)",
            color: "#fff",
            padding: "20px",
            borderRadius: "10px",
            zIndex: 1000000,
            width: `${popupWidth}px`,
            maxHeight: "80vh",
            overflowY: "auto",
            fontFamily: "system-ui, sans-serif",
            fontSize: "14px",
            boxShadow: "0 10px 30px rgba(0,0,0,0.6)",
            border: "1px solid #444",
            backdropFilter: "blur(10px)"
        });

        // Initialize selectedReferences from existing requirement if editing
        if (isEditing && existingRequirement && existingRequirement.components) {
            selectedReferences.clear(); // Clear existing references
            existingRequirement.components.forEach(ref => {
                selectedReferences.set(ref.name, {
                    description: ref.description,
                    componentDetails: ref.componentDetails,
                    timestamp: ref.timestamp
                });
            });
        } else if (isNewComponent) {
            // For new components, always add App reference
            selectedReferences.clear(); // Clear any existing references
            addAppComponentReference();
        }

        const detailsHTML = !isNewComponent ? `
            <div style="background: rgba(0,224,255,0.1); padding: 12px; border-radius: 8px; margin-bottom: 15px; border-left: 4px solid #00e0ff;">
                <div style="font-size: 12px; color: #00e0ff; font-weight: bold; margin-bottom: 8px;">📋 COMPONENT DETAILS</div>
                <div style="display: grid; grid-template-columns: 1fr 1fr; gap: 6px; font-size: 12px;">
                    <div><span style="color: #888;">Name:</span> ${componentName}</div>
                    <div><span style="color: #888;">Tag:</span> ${componentDetails.tagName || 'N/A'}</div>
                    <div><span style="color: #888;">ID:</span> ${componentDetails.id || 'None'}</div>
                    ${componentDetails.rect ? `
                        <div><span style="color: #888;">Size:</span> ${componentDetails.rect.width}×${componentDetails.rect.height}px</div>
                    ` : ''}
                </div>
            </div>
            <div style="font-size: 12px; color: #aaa; margin-bottom: 12px; background: rgba(0,0,0,0.3); padding: 8px; border-radius: 6px; word-break: break-all;">
                ${domPath}
            </div>
            ${elementText ? `<div style="font-size: 13px; color: #ccc; margin-bottom: 12px; padding: 10px; background: rgba(255,255,255,0.05); border-radius: 6px; border-left: 3px solid #666;">
                📝 "${elementText}"
            </div>` : ''}
        ` : '';

        box.innerHTML = `
            <div id="popupHeader" style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 15px; padding: 10px; background: rgba(0,0,0,0.3); border-radius: 8px; cursor: move;">
                <div style="display: flex; align-items: center; gap: 10px;">
                    <b style="color: #00e0ff; font-size: 16px;">
                        ${isEditing ? '✏️ Edit Requirement' : (isNewComponent ? '🆕 Create New Component' : '✏️ Modify Component')}
                    </b>
                    ${!isNewComponent ? `<span style="font-size: 14px; color: #ccc;">${componentName}</span>` : ''}
                    ${!isNewComponent && isReference ? `<span style="font-size: 11px; color: #000; background: #ffaa00; padding: 2px 8px; border-radius: 10px; font-weight: bold;">⭐ Reference</span>` : ''}
                </div>
                <button id="closeBox" style="
                    background: #ff4444;
                    border: none;
                    color: #fff;
                    font-size: 18px;
                    cursor: pointer;
                    padding: 0;
                    width: 28px;
                    height: 28px;
                    display: flex;
                    align-items: center;
                    justify-content: center;
                    border-radius: 4px;
                " title="Close">×</button>
            </div>
            
            ${detailsHTML}
            
            <div style="margin-bottom: 15px;">
                <label style="display: block; font-size: 13px; color: #aaa; margin-bottom: 6px;">Requirement Type *</label>
                <div style="display: flex; gap: 10px;">
                    <label style="display: flex; align-items: center; gap: 6px; cursor: pointer;">
                        <input type="radio" name="requirementType" value="existing" ${!isNewComponent ? 'checked' : ''} style="margin: 0;" ${isEditing ? 'disabled' : ''}>
                        <span style="font-size: 13px;">✏️ Modify Existing Component</span>
                    </label>
                    <label style="display: flex; align-items: center; gap: 6px; cursor: pointer;">
                        <input type="radio" name="requirementType" value="new" ${isNewComponent ? 'checked' : ''} style="margin: 0;" ${isEditing ? 'disabled' : ''}>
                        <span style="font-size: 13px;">🆕 Create New Component</span>
                    </label>
                </div>
            </div>

            <div id="newComponentFields" style="display: ${isNewComponent ? 'block' : 'none'}; margin-bottom: 15px;">
                <div style="display: grid; grid-template-columns: 1fr 1fr; gap: 10px;">
                    <div>
                        <label style="display: block; font-size: 13px; color: #aaa; margin-bottom: 6px;">Component Name *</label>
                        <input type="text" id="newComponentName" placeholder="e.g., ProductList" value="${isEditing && existingRequirement ? existingRequirement.component : ''}" style="
                            width: 100%; 
                            padding: 8px;
                            border: 1px solid #555; 
                            border-radius: 4px;
                            outline: none; 
                            font-size: 13px; 
                            background: #1a1a2a; 
                            color: #fff;
                            font-family: inherit;
                        ">
                    </div>
                    <div>
                        <label style="display: block; font-size: 13px; color: #aaa; margin-bottom: 6px;">Component Type *</label>
                        <select id="newComponentType" style="
                            width: 100%; 
                            padding: 8px;
                            border: 1px solid #555; 
                            border-radius: 4px;
                            outline: none; 
                            font-size: 13px; 
                            background: #1a1a2a; 
                            color: #fff;
                            font-family: inherit;
                        ">
                            <option value="component" ${isEditing && existingRequirement && existingRequirement.componentType === 'component' ? 'selected' : ''}>Component</option>
                            <option value="page" ${isEditing && existingRequirement && existingRequirement.componentType === 'page' ? 'selected' : ''}>Page</option>
                            <option value="layout" ${isEditing && existingRequirement && existingRequirement.componentType === 'layout' ? 'selected' : ''}>Layout</option>
                            <option value="context" ${isEditing && existingRequirement && existingRequirement.componentType === 'context' ? 'selected' : ''}>Context</option>
                            <option value="hook" ${isEditing && existingRequirement && existingRequirement.componentType === 'hook' ? 'selected' : ''}>Hook</option>
                            <option value="util" ${isEditing && existingRequirement && existingRequirement.componentType === 'util' ? 'selected' : ''}>Utility</option>
                        </select>
                    </div>
                </div>
            </div>
            
            <div style="margin-bottom: 12px;">
                <label style="display: block; font-size: 13px; color: #aaa; margin-bottom: 6px;">Feature Request (Global)</label>
                <input type="text" id="featureRequest" placeholder="Overall feature description..." value="${globalFeatureRequest}" style="
                    width: 100%; 
                    padding: 10px;
                    border: 1px solid #555; 
                    border-radius: 6px;
                    outline: none; 
                    font-size: 14px; 
                    background: #1a1a2a; 
                    color: #fff;
                    font-family: inherit;
                ">
            </div>
            
            <div style="margin-bottom: 12px;">
                <label style="display: block; font-size: 13px; color: #aaa; margin-bottom: 6px;">Feature Details (Global)</label>
                <textarea id="featureDetails" placeholder='Describe the feature details, requirements, acceptance criteria...' style="
                    width: 100%; 
                    padding: 10px;
                    border: 1px solid #555; 
                    border-radius: 6px;
                    outline: none; 
                    resize: vertical; 
                    height: 70px; 
                    font-size: 14px; 
                    background: #1a1a2a; 
                    color: #fff;
                    font-family: inherit;
                ">${globalFeatureDetails}</textarea>
            </div>

            <div style="margin-bottom: 15px;">
                <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px;">
                    <div style="font-size: 13px; color: #aaa;">Reference Components:</div>
                    <button id="addMoreReferences" style="
                        background: #00e0ff;
                        color: #000;
                        border: none;
                        padding: 6px 12px;
                        border-radius: 4px;
                        cursor: pointer;
                        font-size: 11px;
                        font-weight: bold;
                        display: flex;
                        align-items: center;
                        gap: 4px;
                    ">🌐 Add More References</button>
                </div>
                <div id="selectedReferences" style="min-height: 60px; border: 1px dashed #555; border-radius: 8px; padding: 12px; background: rgba(255,255,255,0.05);">
                    <div style="color: #666; text-align: center; font-size: 12px; padding: 15px;">
                        No reference components selected yet
                    </div>
                </div>
                <div id="referenceDescriptions" style="margin-top: 10px;"></div>
            </div>
            
            <div style="margin-bottom: 15px;">
                <label style="display: block; font-size: 13px; color: #aaa; margin-bottom: 6px;">Requirement Description *</label>
                <textarea 
                    id="componentRequirement"
                    placeholder="${isNewComponent ? 'Describe what this new component should do...' : 'Describe what should be changed or added to this component...'}" 
                    style="
                        width: 100%; 
                        padding: 12px;
                        border: 1px solid #555; 
                        border-radius: 6px;
                        outline: none; 
                        resize: vertical; 
                        height: 100px; 
                        font-size: 14px; 
                        background: #1a1a2a; 
                        color: #fff;
                        font-family: inherit;
                    "
                >${isEditing && existingRequirement ? existingRequirement.requirement : ''}</textarea>
            </div>
            
            <div style="display: flex; justify-content: space-between; align-items: center; margin-top: 20px;">
                <div>
                    ${!isNewComponent ? `<button id="referenceToggle" style="
                        padding: 8px 12px;
                        background: ${isReference ? '#ffaa00' : '#555'};
                        border: none;
                        border-radius: 4px;
                        cursor: pointer;
                        color: ${isReference ? '#000' : '#fff'};
                        font-size: 12px;
                        font-weight: bold;
                    ">
                        ${isReference ? '⭐ Reference' : '⭐ Set as Reference'}
                    </button>` : ''}
                </div>
                <div>
                    <button id="cancelBtn" style="
                        padding: 10px 20px;
                        background: #666;
                        border: none;
                        border-radius: 6px;
                        cursor: pointer;
                        color: #fff;
                        margin-right: 10px;
                        font-size: 14px;
                    ">Cancel</button>
                    <button id="saveBtn" style="
                        padding: 10px 20px;
                        background: #00ff88;
                        border: none;
                        border-radius: 6px;
                        cursor: pointer;
                        color: #000;
                        font-weight: bold;
                        font-size: 14px;
                    ">${isEditing ? '💾 Update Requirement' : '💾 Save Requirement'}</button>
                </div>
            </div>
        `;

        document.body.appendChild(box);
        activeInputBox = box;

        // Make popup draggable
        makeDraggable(box, box.querySelector("#popupHeader"));

        function updateSelectedReferencesDisplay() {
            const selectedRefsContainer = box.querySelector("#selectedReferences");
            const refDescriptionsContainer = box.querySelector("#referenceDescriptions");
            if (!selectedRefsContainer) return;

            const currentReferences = isNavigatingForReferences ? navigationReferences : selectedReferences;

            selectedRefsContainer.innerHTML = '';
            refDescriptionsContainer.innerHTML = '';

            if (currentReferences.size === 0) {
                selectedRefsContainer.innerHTML = `
                    <div style="color: #666; text-align: center; font-size: 12px; padding: 15px;">
                        No reference components selected yet
                    </div>
                `;
                return;
            }

            const refsList = document.createElement("div");
            refsList.style.display = "flex";
            refsList.style.flexWrap = "wrap";
            refsList.style.gap = "8px";
            refsList.style.marginBottom = "10px";

            // Convert to array for safe iteration
            Array.from(currentReferences.entries()).forEach(([refName, refData]) => {
                const refChip = document.createElement("div");
                refChip.style.cssText = `
                    display: flex;
                    align-items: center;
                    gap: 6px;
                    background: rgba(255,170,0,0.2);
                    border: 1px solid #ffaa00;
                    border-radius: 14px;
                    padding: 4px 10px;
                    font-size: 11px;
                    color: #ffaa00;
                `;

                refChip.innerHTML = `
                    <span>${refName}</span>
                    <button class="remove-ref" data-ref="${refName}" style="
                        background: none;
                        border: none;
                        color: #ffaa00;
                        cursor: pointer;
                        font-size: 12px;
                        padding: 0;
                        width: 14px;
                        height: 14px;
                        display: flex;
                        align-items: center;
                        justify-content: center;
                        border-radius: 50%;
                    ">×</button>
                `;

                refsList.appendChild(refChip);
            });

            selectedRefsContainer.appendChild(refsList);

            // Add description inputs for each reference
            Array.from(currentReferences.entries()).forEach(([refName, refData]) => {
                const descDiv = document.createElement("div");
                descDiv.style.marginBottom = "8px";
                descDiv.innerHTML = `
                    <label style="display: block; font-size: 12px; color: #ffaa00; margin-bottom: 4px;">
                        📝 Description for <strong>${refName}</strong>:
                    </label>
                    <textarea 
                        class="reference-description" 
                        data-ref="${refName}"
                        placeholder="Describe how this reference component relates to the requirement..."
                        style="
                            width: 100%;
                            padding: 8px;
                            border: 1px solid #555;
                            border-radius: 4px;
                            background: #1a1a2a;
                            color: #fff;
                            font-size: 12px;
                            resize: vertical;
                            min-height: 40px;
                        "
                    >${refData.description || ''}</textarea>
                `;
                refDescriptionsContainer.appendChild(descDiv);
            });

            // Add remove event listeners with debouncing
            selectedRefsContainer.querySelectorAll(".remove-ref").forEach(btn => {
                btn.addEventListener("click", debouncedClick((e) => {
                    const refToRemove = e.target.closest("button").getAttribute("data-ref");
                    if (isNavigatingForReferences) {
                        navigationReferences.delete(refToRemove);
                    } else {
                        selectedReferences.delete(refToRemove);
                    }
                    updateSelectedReferencesDisplay();
                }));
            });

            // Add auto-save for description changes
            refDescriptionsContainer.querySelectorAll(".reference-description").forEach(textarea => {
                textarea.addEventListener("input", (e) => {
                    const refName = e.target.getAttribute("data-ref");
                    const description = e.target.value.trim();

                    if (isNavigatingForReferences) {
                        if (navigationReferences.has(refName)) {
                            navigationReferences.get(refName).description = description;
                        }
                    } else {
                        if (selectedReferences.has(refName)) {
                            selectedReferences.get(refName).description = description;
                        }
                    }
                });
            });
        }

        // Requirement type toggle - Add App reference when switching to new component
        const requirementTypeRadios = box.querySelectorAll('input[name="requirementType"]');
        if (requirementTypeRadios.length > 0) {
            requirementTypeRadios.forEach(radio => {
                radio.addEventListener("change", (e) => {
                    const isNew = e.target.value === "new";
                    const newComponentFields = box.querySelector("#newComponentFields");
                    if (newComponentFields) {
                        newComponentFields.style.display = isNew ? "block" : "none";
                    }

                    // Update requirement placeholder
                    const textarea = box.querySelector("#componentRequirement");
                    if (textarea) {
                        textarea.placeholder = isNew ?
                            "Describe what this new component should do..." :
                            "Describe what should be changed or added to this component...";
                    }

                    // Add App reference when switching to "Create New Component"
                    if (isNew && !isEditing) {
                        selectedReferences.clear();
                        addAppComponentReference();
                        updateSelectedReferencesDisplay();
                    }
                });
            });
        }

        // Add More References functionality with debouncing
        const addMoreRefsBtn = box.querySelector("#addMoreReferences");
        if (addMoreRefsBtn) {
            addMoreRefsBtn.addEventListener("click", debouncedClick(() => {
                if (!isNavigatingForReferences) {
                    // Start navigation mode - FIRST SAVE CURRENT DESCRIPTIONS
                    saveReferenceDescriptions(box);

                    isNavigatingForReferences = true;
                    // Convert selectedReferences Map to navigationReferences Map
                    navigationReferences = new Map(selectedReferences);

                    addMoreRefsBtn.textContent = "✅ Finish Adding References";
                    addMoreRefsBtn.style.background = "#00ff88";

                    showNotification("🌐 Navigation mode: Click on any component to add it as reference. You can navigate to other pages. Click 'Finish' when done.", "info");

                    // Add global click listener for navigation
                    document.addEventListener("click", handleNavigationClick, true);
                } else {
                    // Finish navigation mode - AUTO SAVE REFERENCES AND DESCRIPTIONS
                    isNavigatingForReferences = false;

                    // Save all descriptions from textareas before switching back
                    saveReferenceDescriptions(box);

                    selectedReferences = new Map(navigationReferences);

                    addMoreRefsBtn.textContent = "🌐 Add More References";
                    addMoreRefsBtn.style.background = "#00e0ff";

                    showNotification(`✅ Finished adding references. ${selectedReferences.size} references selected.`, "success");

                    // Remove global click listener
                    document.removeEventListener("click", handleNavigationClick, true);
                }
                updateSelectedReferencesDisplay();
            }));
        }

        function handleNavigationClick(e) {
            if (!isNavigatingForReferences) return;

            // Don't handle clicks on the popup itself
            if (e.target.closest(".dev-unified-popup")) return;

            e.preventDefault();
            e.stopPropagation();

            const clickedElement = e.target;
            const clickedComponent = getBestComponentForClick(clickedElement);

            if (clickedComponent && clickedComponent.name) {
                const refName = clickedComponent.name;
                if (!navigationReferences.has(refName)) {
                    // Add reference with default description
                    navigationReferences.set(refName, {
                        description: `Reference component: ${refName}`,
                        componentDetails: clickedComponent.details,
                        timestamp: new Date().toISOString()
                    });
                    updateSelectedReferencesDisplay();
                    showNotification(`✅ Added ${refName} as reference component`, "success");

                    // Highlight the component
                    highlightElement(clickedElement);
                } else {
                    showNotification(`ℹ️ ${refName} is already added as reference`, "info");
                }
            }
        }

        // Save button with debouncing
        const saveBtn = box.querySelector("#saveBtn");
        if (saveBtn) {
            saveBtn.addEventListener("click", debouncedClick(() => {
                const requirementText = box.querySelector("#componentRequirement")?.value.trim() || "";
                const featureRequest = box.querySelector("#featureRequest")?.value.trim() || "";
                const featureDetails = box.querySelector("#featureDetails")?.value.trim() || "";
                const requirementType = box.querySelector('input[name="requirementType"]:checked')?.value || "existing";
                const isNew = requirementType === "new";

                let finalComponentName = componentName;
                let componentType = "component";

                if (isNew) {
                    finalComponentName = box.querySelector("#newComponentName")?.value.trim() || "";
                    componentType = box.querySelector("#newComponentType")?.value || "component";

                    if (!finalComponentName) {
                        showNotification("Please enter a component name for new component", "warning");
                        return;
                    }
                }

                if (!requirementText) {
                    showNotification("Please describe the requirement", "warning");
                    return;
                }

                // Update global feature info
                globalFeatureRequest = featureRequest;
                globalFeatureDetails = featureDetails;
                localStorage.setItem("dev_global_feature_request", globalFeatureRequest);
                localStorage.setItem("dev_global_feature_details", globalFeatureDetails);

                // Use the correct references and collect descriptions
                const finalReferences = isNavigatingForReferences ? navigationReferences : selectedReferences;
                const referenceComponentsArray = [];

                // Convert Map to array for safe iteration
                Array.from(finalReferences.entries()).forEach(([refName, refData]) => {
                    // Get the description from the textarea
                    const descTextarea = box.querySelector(`.reference-description[data-ref="${refName}"]`);
                    const description = descTextarea ? descTextarea.value.trim() : refData.description;

                    referenceComponentsArray.push({
                        name: refName,
                        description: description || `Reference component: ${refName}`,
                        type: 'reference',
                        componentDetails: refData.componentDetails,
                        timestamp: refData.timestamp || new Date().toISOString()
                    });
                });

                const requirementData = {
                    requirement: requirementText,
                    components: referenceComponentsArray,
                    reference_components: referenceComponentsArray.reduce((acc, ref) => {
                        acc[ref.name] = {
                            name: ref.name,
                            description: ref.description,
                            componentDetails: ref.componentDetails
                        };
                        return acc;
                    }, {}),
                    isNewComponent: isNew,
                    componentType: isNew ? componentType : undefined,
                    componentDetails: !isNew ? componentDetails : null,
                    timestamp: isEditing ? existingRequirement.timestamp : new Date().toISOString(),
                    updatedAt: new Date().toISOString()
                };

                // Add component name for existing components
                if (!isNew) {
                    requirementData.component = finalComponentName;
                    requirementData.text = elementText;
                } else {
                    requirementData.component = finalComponentName;
                }

                if (isEditing) {
                    // Update existing requirement
                    selections[editingRequirementIndex] = requirementData;
                    showNotification(`✅ Requirement updated for ${finalComponentName} with ${referenceComponentsArray.length} reference components`, "success");
                } else {
                    // Add new requirement
                    selections.push(requirementData);
                    showNotification(`✅ ${isNew ? 'New component' : 'Requirement'} saved for ${finalComponentName} with ${referenceComponentsArray.length} reference components`, "success");
                }

                saveSelections();
                updateCount();

                // Cleanup navigation mode if active
                if (isNavigatingForReferences) {
                    document.removeEventListener("click", handleNavigationClick, true);
                    isNavigatingForReferences = false;
                }

                // Close popup
                box.remove();
                activeInputBox = null;
                editingRequirementIndex = null;
            }));
        }

        // Reference toggle for existing components with debouncing
        if (!isNewComponent) {
            const referenceToggle = box.querySelector("#referenceToggle");
            if (referenceToggle) {
                referenceToggle.addEventListener("click", debouncedClick(() => {
                    if (referenceComponents[componentName]) {
                        delete referenceComponents[componentName];
                        showNotification(`❌ ${componentName} removed as reference`, "info");
                    } else {
                        referenceComponents[componentName] = {
                            name: componentName,
                            text: elementText,
                            description: `Reference component: ${componentName}`,
                            timestamp: new Date().toISOString(),
                            componentDetails: componentDetails
                        };
                        showNotification(`⭐ ${componentName} set as reference component`, "success");
                    }
                    saveReferenceComponents();
                    updateCount();

                    // Refresh the popup to show updated reference status
                    box.remove();
                    showUnifiedPopup(x, y, target, componentName, domPath, isNewComponent, editingRequirementIndex);
                }));
            }
        }

        // Cancel button with debouncing
        const cancelBtn = box.querySelector("#cancelBtn");
        if (cancelBtn) {
            cancelBtn.addEventListener("click", debouncedClick(() => {
                if (isNavigatingForReferences) {
                    document.removeEventListener("click", handleNavigationClick, true);
                    isNavigatingForReferences = false;
                }
                box.remove();
                activeInputBox = null;
                editingRequirementIndex = null;
            }));
        }

        // Close button with debouncing
        const closeBox = box.querySelector("#closeBox");
        if (closeBox) {
            closeBox.addEventListener("click", debouncedClick(() => {
                if (isNavigatingForReferences) {
                    document.removeEventListener("click", handleNavigationClick, true);
                    isNavigatingForReferences = false;
                }
                box.remove();
                activeInputBox = null;
                editingRequirementIndex = null;
            }));
        }

        updateSelectedReferencesDisplay();
    }

    // ===== Edit Requirement Function =====
    function editRequirement(index) {
        const requirement = selections[index];

        // Close any existing modals
        if (activeModal) {
            document.querySelector(".dev-modal-overlay")?.remove();
            activeModal = null;
        }

        // For existing components, we need to find the element on the page
        if (!requirement.isNewComponent && requirement.componentDetails) {
            // Try to find the element by DOM path
            const element = findElementByDomPath(requirement.componentDetails.domPath);
            if (element) {
                const rect = element.getBoundingClientRect();
                showUnifiedPopup(
                    rect.left + rect.width / 2,
                    rect.top + rect.height / 2,
                    element,
                    requirement.component,
                    requirement.componentDetails.domPath,
                    false,
                    index
                );
                highlightElement(element);
            } else {
                // If element not found, show popup in center of screen
                showUnifiedPopup(
                    window.innerWidth / 2,
                    window.innerHeight / 2,
                    null,
                    requirement.component,
                    requirement.componentDetails.domPath || '',
                    false,
                    index
                );
            }
        } else {
            // For new components or when element not found, show popup in center
            showUnifiedPopup(
                window.innerWidth / 2,
                window.innerHeight / 2,
                null,
                requirement.component,
                '',
                requirement.isNewComponent,
                index
            );
        }
    }

    function findElementByDomPath(domPath) {
        try {
            if (!domPath) return null;
            return document.querySelector(domPath);
        } catch (e) {
            console.error("Error finding element by DOM path:", e);
            return null;
        }
    }

    // ===== Draggable Functionality =====
    function makeDraggable(element, handle) {
        let isDragging = false;
        let startX, startY, initialX, initialY;

        if (handle) {
            handle.addEventListener("mousedown", startDrag);
        }

        function startDrag(e) {
            isDragging = true;
            startX = e.clientX;
            startY = e.clientY;
            initialX = parseInt(element.style.left) || 0;
            initialY = parseInt(element.style.top) || 0;

            document.addEventListener("mousemove", drag);
            document.addEventListener("mouseup", stopDrag);

            e.preventDefault();
        }

        function drag(e) {
            if (!isDragging) return;

            const dx = e.clientX - startX;
            const dy = e.clientY - startY;

            let newX = initialX + dx;
            let newY = initialY + dy;

            // Keep within viewport with some padding
            const padding = 10;
            newX = Math.max(padding, Math.min(newX, window.innerWidth - element.offsetWidth - padding));
            newY = Math.max(padding, Math.min(newY, window.innerHeight - element.offsetHeight - padding));

            element.style.left = `${newX}px`;
            element.style.top = `${newY}px`;
        }

        function stopDrag() {
            isDragging = false;
            document.removeEventListener("mousemove", drag);
            document.removeEventListener("mouseup", stopDrag);
        }
    }

    // ===== Toolbar =====
    function buildToolbar() {
        const existingToolbar = document.querySelector(".dev-toolbar");
        if (existingToolbar) {
            existingToolbar.remove();
        }

        toolbar = document.createElement("div");
        toolbar.className = "dev-toolbar";
        Object.assign(toolbar.style, {
            position: "fixed",
            bottom: "20px",
            right: "20px",
            zIndex: 1000001,
            background: "rgba(30, 30, 40, 0.95)",
            color: "#fff",
            padding: "15px",
            borderRadius: "10px",
            fontFamily: "system-ui, sans-serif",
            fontSize: "14px",
            boxShadow: "0 8px 25px rgba(0,0,0,0.4)",
            border: "1px solid #444",
            backdropFilter: "blur(10px)",
            minWidth: "200px"
        });

        const referenceCount = Object.keys(referenceComponents).length;

        toolbar.innerHTML = `
            <div style="display: flex; align-items: center; gap: 10px; margin-bottom: 12px;">
                <span style="font-weight: bold; color: #00e0ff; font-size: 15px;">🧠 Dev Assistant</span>
                <span id="countBadge" style="
                    background: #00e0ff; 
                    color: #000; 
                    padding: 2px 8px; 
                    border-radius: 12px; 
                    font-size: 12px; 
                    font-weight: bold;
                    min-width: 20px;
                    text-align: center;
                ">${selections.length}</span>
                <span id="refBadge" style="
                    background: #ffaa00; 
                    color: #000; 
                    padding: 2px 8px; 
                    border-radius: 12px; 
                    font-size: 12px; 
                    font-weight: bold;
                    min-width: 20px;
                    text-align: center;
                ">${referenceCount}</span>
            </div>
            
            <div style="margin-bottom: 12px; padding: 8px; background: rgba(0,255,136,0.1); border-radius: 6px; border: 1px solid #00ff88;">
                <div style="font-size: 12px; color: #00ff88; text-align: center; font-weight: bold;">
                    🎯 Double-click anywhere to add requirements
                </div>
            </div>
            
            <div style="display: flex; gap: 8px; flex-wrap: wrap;">
                <button id="reviewBtn" title="Review requirements" style="flex: 1;">📝 Review</button>
                <button id="referencesBtn" title="Manage references" style="flex: 1;">⭐ Refs</button>
                <button id="sendBtn" title="Send to backend" style="flex: 1;">🚀 Send</button>
                <button id="clearBtn" title="Clear all" style="flex: 1;">🗑️ Clear</button>
            </div>
        `;

        document.body.appendChild(toolbar);
        makeDraggable(toolbar, toolbar);

        // Style buttons
        toolbar.querySelectorAll("button").forEach(btn => {
            Object.assign(btn.style, {
                padding: "8px 12px",
                border: "none",
                borderRadius: "6px",
                background: "#444",
                color: "#fff",
                cursor: "pointer",
                fontSize: "12px",
                fontWeight: "500"
            });

            btn.onmouseenter = () => {
                btn.style.background = "#555";
            };
            btn.onmouseleave = () => {
                btn.style.background = "#444";
            };
        });

        // Special button styles with debouncing
        const sendBtn = toolbar.querySelector("#sendBtn");
        const referencesBtn = toolbar.querySelector("#referencesBtn");
        const reviewBtn = toolbar.querySelector("#reviewBtn");
        const clearBtn = toolbar.querySelector("#clearBtn");

        if (sendBtn) {
            sendBtn.style.background = "#00e0ff";
            sendBtn.style.color = "#000";
            sendBtn.addEventListener("click", debouncedClick(sendToBackend));
        }

        if (referencesBtn) {
            referencesBtn.style.background = "#ffaa00";
            referencesBtn.style.color = "#000";
            referencesBtn.addEventListener("click", debouncedClick(showReferencesModal));
        }

        if (reviewBtn) {
            reviewBtn.addEventListener("click", debouncedClick(showReviewModal));
        }

        if (clearBtn) {
            clearBtn.addEventListener("click", debouncedClick(() => {
                if (selections.length > 0 || Object.keys(referenceComponents).length > 0) {
                    if (confirm("Clear all requirements and references?")) {
                        clearSelections();
                        showNotification("🧹 All requirements and references cleared", "info");
                    }
                } else {
                    showNotification("Nothing to clear", "info");
                }
            }));
        }
    }

    function updateCount() {
        if (toolbar) {
            const countBadge = toolbar.querySelector("#countBadge");
            const refBadge = toolbar.querySelector("#refBadge");
            if (countBadge) countBadge.textContent = selections.length;
            if (refBadge) refBadge.textContent = Object.keys(referenceComponents).length;
        }
    }

    // ===== Review Modal =====
    function showReviewModal() {
        if (activeModal) return;
        activeModal = 'review';

        const overlay = document.createElement("div");
        Object.assign(overlay.style, {
            position: "fixed",
            left: 0,
            top: 0,
            width: "100%",
            height: "100%",
            background: "rgba(0,0,0,0.8)",
            zIndex: 1000002,
            display: "flex",
            justifyContent: "center",
            alignItems: "center",
            backdropFilter: "blur(5px)"
        });

        const modal = document.createElement("div");
        Object.assign(modal.style, {
            background: "#1a1a2a",
            color: "#fff",
            padding: "25px",
            borderRadius: "12px",
            width: "90%",
            maxWidth: "900px",
            maxHeight: "80%",
            overflowY: "auto",
            border: "1px solid #444",
            boxShadow: "0 20px 40px rgba(0,0,0,0.5)"
        });

        const newComponents = selections.filter(req => req.isNewComponent);
        const existingComponents = selections.filter(req => !req.isNewComponent);

        modal.innerHTML = `
            <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 20px; border-bottom: 1px solid #444; padding-bottom: 15px;">
                <h3 style="margin: 0; color: #00e0ff; font-size: 18px;">📝 Requirements Review</h3>
                <button id="closeReview" style="
                    background: none; 
                    border: none; 
                    color: #fff; 
                    font-size: 24px; 
                    cursor: pointer;
                    padding: 0;
                    width: 30px;
                    height: 30px;
                    display: flex;
                    align-items: center;
                    justify-content: center;
                ">×</button>
            </div>

            <div style="margin-bottom: 20px;">
                <div style="font-size: 14px; color: #aaa; display: flex; gap: 15px; margin-bottom: 15px;">
                    <span>📋 ${selections.length} requirement(s)</span>
                    <span>⭐ ${Object.keys(referenceComponents).length} reference(s)</span>
                    <span>🆕 ${newComponents.length} new component(s)</span>
                    <span>✏️ ${existingComponents.length} existing component(s)</span>
                </div>
                
                ${globalFeatureRequest ? `<div style="background: rgba(255,255,255,0.05); padding: 15px; border-radius: 8px; margin-bottom: 15px;">
                    <div style="font-size: 14px; color: #00e0ff; margin-bottom: 8px; font-weight: bold;">Feature Request</div>
                    <div style="font-size: 13px; color: #ccc;">${globalFeatureRequest}</div>
                </div>` : ''}
                
                ${globalFeatureDetails ? `<div style="background: rgba(255,255,255,0.05); padding: 15px; border-radius: 8px; margin-bottom: 15px;">
                    <div style="font-size: 14px; color: #00e0ff; margin-bottom: 8px; font-weight: bold;">Feature Details</div>
                    <div style="font-size: 13px; color: #ccc; white-space: pre-wrap;">${globalFeatureDetails}</div>
                </div>` : ''}
            </div>
            
            ${newComponents.length > 0 ? `
            <div style="margin-bottom: 20px;">
                <h4 style="color: #00ff88; margin-bottom: 10px; font-size: 16px;">🆕 New Components to Create</h4>
                <div id="newComponentsList"></div>
            </div>
            ` : ''}
            
            ${existingComponents.length > 0 ? `
            <div style="margin-bottom: 20px;">
                <h4 style="color: #00e0ff; margin-bottom: 10px; font-size: 16px;">✏️ Existing Components to Modify</h4>
                <div id="existingComponentsList"></div>
            </div>
            ` : ''}
            
            ${selections.length === 0 ? `
            <div style="text-align: center; padding: 40px; color: #666; background: rgba(255,255,255,0.05); border-radius: 8px;">
                <div style="font-size: 48px; margin-bottom: 10px;">📝</div>
                <div style="font-size: 16px; margin-bottom: 8px;">No requirements yet</div>
                <div style="font-size: 13px; color: #888;">Double-click anywhere on the page to add requirements</div>
            </div>
            ` : ''}
            
            <div style="margin-top: 20px; text-align: right; border-top: 1px solid #444; padding-top: 15px;">
                <button id="exportJson" style="
                    padding: 10px 16px;
                    background: #555;
                    border: none;
                    border-radius: 6px;
                    color: #fff;
                    cursor: pointer;
                    margin-right: 10px;
                    font-size: 13px;
                ">📥 Export JSON</button>
                <button id="closeModal" style="
                    padding: 10px 20px;
                    background: #00e0ff;
                    border: none;
                    border-radius: 6px;
                    color: #000;
                    cursor: pointer;
                    font-weight: bold;
                    font-size: 13px;
                ">Close</button>
            </div>
        `;

        overlay.appendChild(modal);
        document.body.appendChild(overlay);
        makeDraggable(modal, modal.querySelector('h3'));

        // Populate requirements lists
        if (newComponents.length > 0) {
            const newComponentsList = modal.querySelector("#newComponentsList");
            if (newComponentsList) {
                newComponents.forEach((req, index) => {
                    const reqElement = document.createElement("div");
                    reqElement.style.cssText = `
                        background: rgba(0,255,136,0.1);
                        padding: 15px;
                        margin-bottom: 12px;
                        border-radius: 8px;
                        border-left: 4px solid #00ff88;
                    `;

                    const refComponentsHTML = req.components && req.components.length > 0 ? `
                        <div style="margin-top: 8px;">
                            <div style="font-size: 11px; color: #ffaa00; font-weight: bold; margin-bottom: 4px;">Reference Components:</div>
                            <div style="display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 8px;">
                                ${req.components.map(ref => `
                                    <span style="background: rgba(255,170,0,0.2); color: #ffaa00; padding: 2px 8px; border-radius: 10px; font-size: 10px; border: 1px solid #ffaa00;">
                                        ${ref.name}
                                    </span>
                                `).join('')}
                            </div>
                            ${req.components.map(ref => `
                                <div style="font-size: 11px; color: #ccc; margin-bottom: 4px;">
                                    <strong>${ref.name}:</strong> ${ref.description}
                                </div>
                            `).join('')}
                        </div>
                    ` : '';

                    reqElement.innerHTML = `
                        <div style="display: flex; justify-content: space-between; align-items: flex-start; margin-bottom: 8px;">
                            <div style="flex: 1;">
                                <b style="color: #00ff88; font-size: 15px;">${req.component}</b>
                                <div style="display: flex; align-items: center; gap: 8px; margin-top: 4px;">
                                    <span style="background: #00ff88; color: #000; padding: 2px 6px; border-radius: 10px; font-size: 10px; font-weight: bold;">
                                        NEW ${req.componentType?.toUpperCase() || 'COMPONENT'}
                                    </span>
                                </div>
                            </div>
                            <div style="display: flex; gap: 5px;">
                                <button class="editReq" data-index="${selections.indexOf(req)}" style="
                                    background: #00e0ff; 
                                    color: #000; 
                                    border: none; 
                                    padding: 6px 10px; 
                                    border-radius: 4px; 
                                    cursor: pointer;
                                    font-size: 11px;
                                    font-weight: bold;
                                ">✏️ Edit</button>
                                <button class="deleteReq" data-index="${selections.indexOf(req)}" style="
                                    background: #ff4444; 
                                    color: #fff; 
                                    border: none; 
                                    padding: 6px 10px; 
                                    border-radius: 4px; 
                                    cursor: pointer;
                                    font-size: 11px;
                                    font-weight: bold;
                                ">🗑️ Delete</button>
                            </div>
                        </div>
                        <div style="margin: 10px 0; font-size: 14px; line-height: 1.4; background: rgba(0,0,0,0.3); padding: 10px; border-radius: 4px;">
                            ${req.requirement}
                        </div>
                        ${refComponentsHTML}
                        <div style="font-size: 10px; color: #888; margin-top: 8px;">
                            Created: ${new Date(req.timestamp).toLocaleString()} 
                            ${req.updatedAt ? `| Updated: ${new Date(req.updatedAt).toLocaleString()}` : ''}
                        </div>
                    `;
                    newComponentsList.appendChild(reqElement);
                });
            }
        }

        if (existingComponents.length > 0) {
            const existingComponentsList = modal.querySelector("#existingComponentsList");
            if (existingComponentsList) {
                existingComponents.forEach((req, index) => {
                    const reqElement = document.createElement("div");
                    reqElement.style.cssText = `
                        background: rgba(255,255,255,0.05);
                        padding: 15px;
                        margin-bottom: 12px;
                        border-radius: 8px;
                        border-left: 4px solid #00e0ff;
                    `;

                    const refComponentsHTML = req.components && req.components.length > 0 ? `
                        <div style="margin-top: 8px;">
                            <div style="font-size: 11px; color: #ffaa00; font-weight: bold; margin-bottom: 4px;">Reference Components:</div>
                            <div style="display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 8px;">
                                ${req.components.map(ref => `
                                    <span style="background: rgba(255,170,0,0.2); color: #ffaa00; padding: 2px 8px; border-radius: 10px; font-size: 10px; border: 1px solid #ffaa00;">
                                        ${ref.name}
                                    </span>
                                `).join('')}
                            </div>
                            ${req.components.map(ref => `
                                <div style="font-size: 11px; color: #ccc; margin-bottom: 4px;">
                                    <strong>${ref.name}:</strong> ${ref.description}
                                </div>
                            `).join('')}
                        </div>
                    ` : '';

                    reqElement.innerHTML = `
                        <div style="display: flex; justify-content: space-between; align-items: flex-start; margin-bottom: 8px;">
                            <div style="flex: 1;">
                                <b style="color: #00e0ff; font-size: 15px;">${req.component}</b>
                                <div style="display: flex; align-items: center; gap: 8px; margin-top: 4px;">
                                    ${referenceComponents[req.component] ? `<span style="background: #ffaa00; color: #000; padding: 2px 6px; border-radius: 10px; font-size: 10px; font-weight: bold;">REFERENCE</span>` : ''}
                                </div>
                            </div>
                            <div style="display: flex; gap: 5px;">
                                <button class="editReq" data-index="${selections.indexOf(req)}" style="
                                    background: #00e0ff; 
                                    color: #000; 
                                    border: none; 
                                    padding: 6px 10px; 
                                    border-radius: 4px; 
                                    cursor: pointer;
                                    font-size: 11px;
                                    font-weight: bold;
                                ">✏️ Edit</button>
                                <button class="deleteReq" data-index="${selections.indexOf(req)}" style="
                                    background: #ff4444; 
                                    color: #fff; 
                                    border: none; 
                                    padding: 6px 10px; 
                                    border-radius: 4px; 
                                    cursor: pointer;
                                    font-size: 11px;
                                    font-weight: bold;
                                ">🗑️ Delete</button>
                            </div>
                        </div>
                        <div style="margin: 10px 0; font-size: 14px; line-height: 1.4; background: rgba(0,0,0,0.3); padding: 10px; border-radius: 4px;">
                            ${req.requirement}
                        </div>
                        ${refComponentsHTML}
                        ${req.text ? `<div style="font-size: 12px; color: #ccc; margin-bottom: 8px; padding: 6px; background: rgba(255,255,255,0.05); border-radius: 4px;">
                            📝 "${req.text}"
                        </div>` : ''}
                        <div style="font-size: 10px; color: #888; margin-top: 8px;">
                            Created: ${new Date(req.timestamp).toLocaleString()} 
                            ${req.updatedAt ? `| Updated: ${new Date(req.updatedAt).toLocaleString()}` : ''}
                        </div>
                    `;
                    existingComponentsList.appendChild(reqElement);
                });
            }
        }

        // Add delete handlers with debouncing
        modal.querySelectorAll(".deleteReq").forEach(btn => {
            btn.addEventListener("click", debouncedClick((e) => {
                const index = parseInt(e.target.getAttribute("data-index"));
                if (confirm("Delete this requirement?")) {
                    selections.splice(index, 1);
                    saveSelections();
                    overlay.remove();
                    activeModal = null;
                    updateCount();
                    showReviewModal();
                }
            }));
        });

        // Add edit handlers with debouncing
        modal.querySelectorAll(".editReq").forEach(btn => {
            btn.addEventListener("click", debouncedClick((e) => {
                const index = parseInt(e.target.getAttribute("data-index"));
                overlay.remove();
                activeModal = null;
                editRequirement(index);
            }));
        });

        // Export JSON with debouncing
        const exportJsonBtn = modal.querySelector("#exportJson");
        if (exportJsonBtn) {
            exportJsonBtn.addEventListener("click", debouncedClick(() => {
                const dataStr = JSON.stringify({
                    requirements: selections,
                    globalFeatureRequest,
                    globalFeatureDetails,
                    referenceComponents
                }, null, 2);
                const blob = new Blob([dataStr], { type: "application/json" });
                const url = URL.createObjectURL(blob);
                const a = document.createElement("a");
                a.href = url;
                a.download = `dev-requirements-${new Date().toISOString().split('T')[0]}.json`;
                a.click();
                URL.revokeObjectURL(url);
                showNotification("📥 Requirements exported", "success");
            }));
        }

        // Close handlers with debouncing
        const closeModal = () => {
            overlay.remove();
            activeModal = null;
        };

        const closeReview = modal.querySelector("#closeReview");
        const closeModalBtn = modal.querySelector("#closeModal");

        if (closeReview) closeReview.addEventListener("click", debouncedClick(closeModal));
        if (closeModalBtn) closeModalBtn.addEventListener("click", debouncedClick(closeModal));

        overlay.addEventListener("click", (e) => {
            if (e.target === overlay) {
                closeModal();
            }
        });
    }

    function showReferencesModal() {
        if (activeModal) return;
        activeModal = 'references';

        const overlay = document.createElement("div");
        Object.assign(overlay.style, {
            position: "fixed",
            left: 0,
            top: 0,
            width: "100%",
            height: "100%",
            background: "rgba(0,0,0,0.8)",
            zIndex: 1000002,
            display: "flex",
            justifyContent: "center",
            alignItems: "center"
        });

        const modal = document.createElement("div");
        Object.assign(modal.style, {
            background: "#1a1a2a",
            color: "#fff",
            padding: "25px",
            borderRadius: "12px",
            width: "500px",
            maxHeight: "70%",
            overflowY: "auto",
            border: "1px solid #444"
        });

        modal.innerHTML = `
            <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 20px; border-bottom: 1px solid #444; padding-bottom: 15px;">
                <h3 style="color: #ffaa00; margin: 0; font-size: 18px;">⭐ Reference Components</h3>
                <button id="closeRefs" style="
                    background: none; 
                    border: none; 
                    color: #fff; 
                    font-size: 24px; 
                    cursor: pointer;
                ">×</button>
            </div>
            <div id="referencesList"></div>
            <div style="margin-top: 20px; text-align: right; border-top: 1px solid #444; padding-top: 15px;">
                <button id="closeRefsBtn" style="
                    padding: 10px 20px;
                    background: #00e0ff;
                    border: none;
                    border-radius: 6px;
                    color: #000;
                    cursor: pointer;
                    font-weight: bold;
                ">Close</button>
            </div>
        `;

        const refsList = modal.querySelector("#referencesList");
        const refKeys = Object.keys(referenceComponents);

        if (refKeys.length === 0) {
            refsList.innerHTML = `
                <div style="text-align: center; padding: 40px; color: #666;">
                    <div style="font-size: 48px; margin-bottom: 10px;">⭐</div>
                    <div>No reference components set</div>
                    <div style="font-size: 13px; color: #888; margin-top: 8px;">Click "Set as Reference" on any component</div>
                </div>
            `;
        } else {
            refKeys.forEach(refName => {
                const ref = referenceComponents[refName];
                const refElement = document.createElement("div");
                refElement.style.cssText = `
                    background: rgba(255,255,255,0.05);
                    padding: 15px;
                    margin-bottom: 12px;
                    border-radius: 8px;
                    border-left: 4px solid #ffaa00;
                `;

                refElement.innerHTML = `
                    <div style="display: flex; justify-content: space-between; align-items: flex-start;">
                        <div style="flex: 1;">
                            <b style="color: #ffaa00; font-size: 15px;">${refName}</b>
                            <div style="font-size: 12px; color: #ccc; margin-top: 4px;">
                                ${ref.description || "No description"}
                            </div>
                            <div style="font-size: 11px; color: #888; margin-top: 4px;">
                                ${new Date(ref.timestamp).toLocaleString()}
                            </div>
                        </div>
                        <button class="removeRef" data-ref="${refName}" style="
                            background: #ff4444; 
                            color: #fff; 
                            border: none; 
                            padding: 6px 10px; 
                            border-radius: 4px; 
                            cursor: pointer;
                            font-size: 11px;
                            font-weight: bold;
                        ">🗑️ Remove</button>
                    </div>
                `;
                refsList.appendChild(refElement);
            });

            // Add remove handlers with debouncing
            modal.querySelectorAll(".removeRef").forEach(btn => {
                btn.addEventListener("click", debouncedClick((e) => {
                    const refName = e.target.getAttribute("data-ref");
                    if (confirm(`Remove "${refName}" as reference?`)) {
                        delete referenceComponents[refName];
                        saveReferenceComponents();
                        overlay.remove();
                        activeModal = null;
                        updateCount();
                        showReferencesModal();
                    }
                }));
            });
        }

        // Close handlers with debouncing
        const closeModal = () => {
            overlay.remove();
            activeModal = null;
        };

        const closeRefs = modal.querySelector("#closeRefs");
        const closeRefsBtn = modal.querySelector("#closeRefsBtn");

        if (closeRefs) closeRefs.addEventListener("click", debouncedClick(closeModal));
        if (closeRefsBtn) closeRefsBtn.addEventListener("click", debouncedClick(closeModal));

        overlay.addEventListener("click", (e) => {
            if (e.target === overlay) {
                closeModal();
            }
        });

        overlay.appendChild(modal);
        document.body.appendChild(overlay);
        makeDraggable(modal, modal.querySelector('h3'));
    }

    // ===== Backend Communication =====
    async function sendToBackend() {
        if (!selections.length) {
            showNotification("No requirements to send!", "warning");
            return;
        }

        try {
            showNotification("📤 Sending requirements to backend...", "info");

            const payload = {
                requirements: selections,
                globalFeatureRequest,
                globalFeatureDetails,
                referenceComponents
            };

            console.log("📤 Sending payload:", payload);

            // Simulate API call - replace with your actual backend URL
            const response = await fetch("http://localhost:8000/api/llm_requirements", {
                method: "POST",
                headers: {
                    "Content-Type": "application/json",
                },
                body: JSON.stringify(payload)
            });

            if (!response.ok) {
                throw new Error(`HTTP ${response.status}: ${response.statusText}`);
            }

            const data = await response.json();
            console.log("✅ Backend response:", data);

            showNotification("✅ Requirements sent successfully!", "success");

            if (confirm("Requirements sent successfully! Clear current requirements?")) {
                clearSelections();
            }

        } catch (error) {
            console.error("❌ Send failed:", error);
            showNotification("❌ Failed to send requirements. Check console for details.", "error");
        }
    }

    // ===== Event Listeners =====
    function setupEventListeners() {
        // Double-click listener for opening requirement popup
        document.addEventListener("dblclick", (e) => {
            // Don't handle double-clicks on popups, toolbars, or modals
            if (activeInputBox ||
                e.target.closest(".dev-unified-popup") ||
                e.target.closest(".dev-toolbar") ||
                e.target.closest(".dev-modal-overlay")) {
                return;
            }

            // Don't handle double-clicks when in reference navigation mode
            if (isNavigatingForReferences) return;

            const clickedElement = e.target;
            const bestComponent = getBestComponentForClick(clickedElement);

            if (bestComponent) {
                highlightElement(clickedElement);
                showUnifiedPopup(
                    e.clientX,
                    e.clientY,
                    bestComponent.node,
                    bestComponent.name,
                    bestComponent.domPath,
                    false
                );
            }
        }, true);

        document.addEventListener("keydown", (e) => {
            if (e.key === "Escape") {
                if (activeInputBox) {
                    if (isNavigatingForReferences) {
                        document.removeEventListener("click", handleNavigationClick, true);
                        isNavigatingForReferences = false;
                    }
                    activeInputBox.remove();
                    activeInputBox = null;
                    editingRequirementIndex = null;
                }
                if (activeModal) {
                    document.querySelector(".dev-modal-overlay")?.remove();
                    activeModal = null;
                }
            }

            if (e.key === "r" && (e.ctrlKey || e.metaKey)) {
                e.preventDefault();
                showReviewModal();
            }
        });
    }

    // ===== Initialize =====
    function initialize() {
        console.log("🚀 Initializing Dev Assistant...");

        // Clean up any existing instances
        document.querySelectorAll(".dev-toolbar, .dev-unified-popup, .dev-modal-overlay").forEach(el => el.remove());

        buildToolbar();
        setupEventListeners();

        setTimeout(() => {
            showNotification("🧠 Dev Assistant Ready - Double-click anywhere to add requirements", "success");
        }, 500);

        console.log("✅ Dev Assistant initialized successfully");
        console.log(`📊 ${selections.length} requirements, ${Object.keys(referenceComponents).length} references loaded`);
    }

    // Start the application
    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", initialize);
    } else {
        initialize();
    }

})();
