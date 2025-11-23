(function() {
    'use strict';

    // Only run on localhost
    // if (!["localhost", "127.0.0.1", "0.0.0.0"].includes(window.location.hostname)) {
    //     return;
    // }

    console.log("🧠 Dev Assistant Loading...");

    // ===== Persistent state =====
    let selections = JSON.parse(localStorage.getItem("dev_requirements") || "[]");
    let referenceComponents = JSON.parse(localStorage.getItem("dev_reference_components") || "{}");
    let activeInputBox = null;
    let toolbar = null;
    let globalFeatureRequest = "";
    let globalFeatureDetails = "";
    let activeModal = null;

    // ===== New Component Mode State =====
    let isNewComponentMode = false;

    // ===== Enhanced Component Details Functions =====
    function getComponentDetails(node) {
        if (!node) return {};

        const parentComponentName = getParentComponentName(node);
        const parentComponentDetails = getParentComponentDetails(node);
        const childComponentNames = getChildComponentNames(node);
        const childComponentsDetails = getChildComponentsDetails(node);

        const details = {
            name: getReactComponentName(node),
            domPath: getEnhancedDomPath(node),
            textContent: getElementTextContent(node),
            tagName: node.tagName?.toLowerCase(),
            className: node.className,
            id: node.id,
            rect: node.getBoundingClientRect() ? {
                width: Math.round(node.getBoundingClientRect().width),
                height: Math.round(node.getBoundingClientRect().height),
                top: Math.round(node.getBoundingClientRect().top),
                left: Math.round(node.getBoundingClientRect().left)
            } : null,
            reactProps: getReactProps(node),
            reactState: getReactState(node),
            computedStyles: getMeaningfulStyles(node),
            ariaAttributes: getAriaAttributes(node),
            parentComponent: parentComponentName,
            parentComponentDetails: parentComponentDetails,
            childComponents: childComponentNames,
            childComponentsDetails: childComponentsDetails,
            siblingComponents: getSiblingComponents(node),
            timestamp: new Date().toISOString()
        };

        return details;
    }

    function getParentComponentDetails(node) {
        let parent = node.parentElement;
        let depth = 0;
        while (parent && depth < 3) {
            const parentName = getReactComponentName(parent);
            if (parentName && parentName !== 'Unknown') {
                return {
                    name: parentName,
                    tagName: parent.tagName?.toLowerCase(),
                    className: parent.className,
                    id: parent.id,
                    textContent: getElementTextContent(parent),
                    depth: depth,
                    reactProps: getReactProps(parent),
                    reactState: getReactState(parent),
                    computedStyles: getMeaningfulStyles(parent)
                };
            }
            parent = parent.parentElement;
            depth++;
        }
        return null;
    }

    function getSiblingComponents(node) {
        const siblings = [];
        if (node.parentElement) {
            const parent = node.parentElement;
            const children = Array.from(parent.children || []);

            children.forEach(child => {
                if (child !== node) {
                    const siblingName = getReactComponentName(child);
                    if (siblingName && siblingName !== 'Unknown') {
                        siblings.push({
                            name: siblingName,
                            tagName: child.tagName?.toLowerCase(),
                            className: child.className,
                            id: child.id,
                            textContent: getElementTextContent(child),
                            position: children.indexOf(child),
                            reactProps: getReactProps(child),
                            reactState: getReactState(child)
                        });
                    }
                }
            });
        }
        return siblings;
    }

    function getChildComponentsDetails(node) {
        const children = Array.from(node.children || []);
        const childDetails = [];

        children.forEach((child, index) => {
            const childName = getReactComponentName(child);
            if (childName && childName !== 'Unknown') {
                childDetails.push({
                    name: childName,
                    tagName: child.tagName?.toLowerCase(),
                    className: child.className,
                    id: child.id,
                    textContent: getElementTextContent(child),
                    index: index,
                    depth: 1,
                    reactProps: getReactProps(child),
                    reactState: getReactState(child),
                    computedStyles: getMeaningfulStyles(child)
                });
            }
        });

        return childDetails;
    }

    function getReactProps(node) {
        const props = {};
        for (const k in node) {
            if (k.startsWith("__reactFiber$") || k.startsWith("__reactInternalInstance$")) {
                let fiber = node[k];
                if (fiber && fiber.memoizedProps) {
                    Object.keys(fiber.memoizedProps).forEach(key => {
                        const value = fiber.memoizedProps[key];
                        if (value !== null &&
                            typeof value !== 'object' &&
                            typeof value !== 'function' &&
                            key !== 'children') {
                            props[key] = value;
                        }
                    });
                }
            }
        }
        return props;
    }

    function getReactState(node) {
        for (const k in node) {
            if (k.startsWith("__reactFiber$") || k.startsWith("__reactInternalInstance$")) {
                let fiber = node[k];
                while (fiber) {
                    if (fiber.memoizedState) {
                        return {
                            hasState: true,
                            stateType: typeof fiber.memoizedState
                        };
                    }
                    fiber = fiber.return;
                }
            }
        }
        return { hasState: false };
    }

    function getMeaningfulStyles(node) {
        const styles = {};
        if (node.nodeType === 1) {
            try {
                const computed = window.getComputedStyle(node);
                const meaningfulProps = [
                    'display', 'position', 'flex-direction', 'justify-content', 'align-items',
                    'width', 'height', 'padding', 'margin', 'background-color',
                    'color', 'font-size', 'font-weight', 'border', 'border-radius',
                    'flex', 'grid-template-columns', 'grid-template-rows'
                ];

                meaningfulProps.forEach(prop => {
                    const value = computed.getPropertyValue(prop);
                    if (value && value !== 'none' && value !== 'auto' && value !== '0px') {
                        styles[prop] = value;
                    }
                });
            } catch (e) {
                console.log("Could not compute styles:", e);
            }
        }
        return styles;
    }

    function getAriaAttributes(node) {
        const ariaAttrs = {};
        if (node.attributes) {
            Array.from(node.attributes).forEach(attr => {
                if (attr.name.startsWith('aria-')) {
                    ariaAttrs[attr.name] = attr.value;
                }
            });
        }
        return ariaAttrs;
    }

    function getParentComponentName(node) {
        let parent = node.parentElement;
        let depth = 0;
        while (parent && depth < 3) {
            const parentName = getReactComponentName(parent);
            if (parentName && parentName !== 'Unknown') {
                return parentName;
            }
            parent = parent.parentElement;
            depth++;
        }
        return null;
    }

    function getChildComponentNames(node) {
        const children = Array.from(node.children || []);
        const childComponents = [];

        children.forEach(child => {
            const childName = getReactComponentName(child);
            if (childName && childName !== 'Unknown') {
                childComponents.push(childName);
            }
        });

        return childComponents;
    }

    // ===== Click Detection for New Component Mode =====
    function getBestComponentForClick(node) {
        if (!node) return null;

        let current = node;
        let bestComponent = null;
        let depth = 0;

        while (current && current.nodeType === 1 && depth < 10) {
            const componentName = getReactComponentName(current);

            if (componentName && componentName !== 'Unknown' && componentName !== 'element') {
                if (!bestComponent || isBetterComponent(current, bestComponent.node)) {
                    bestComponent = {
                        node: current,
                        name: componentName,
                        domPath: getEnhancedDomPath(current),
                        details: getComponentDetails(current)
                    };
                }
            }

            current = current.parentElement;
            depth++;
        }

        return bestComponent;
    }

    function isBetterComponent(newNode, bestNode) {
        const newIsReact = hasReactName(newNode);
        const bestIsReact = hasReactName(bestNode);

        if (newIsReact && !bestIsReact) return true;
        if (!newIsReact && bestIsReact) return false;

        const newArea = getElementArea(newNode);
        const bestArea = getElementArea(bestNode);

        return newArea < bestArea;
    }

    function hasReactName(node) {
        const name = getReactComponentName(node);
        return name && !name.includes('-') && name !== node.tagName.toLowerCase();
    }

    function getElementArea(node) {
        const rect = node.getBoundingClientRect();
        return rect ? rect.width * rect.height : Infinity;
    }

    // ===== Core Utilities =====
    const saveSelections = () => {
        if (!window.referenceComponents) window.referenceComponents = {};

        selections.forEach(req => {
            if (req.reference_components && Array.isArray(req.reference_components)) {
                req.reference_components.forEach(refObj => {
                    if (!referenceComponents[refObj.name]) {
                        referenceComponents[refObj.name] = {
                            name: refObj.name,
                            description: refObj.description || "",
                        };
                    } else {
                        referenceComponents[refObj.name].description = refObj.description || referenceComponents[refObj.name].description;
                    }
                });
            }
        });

        const dataToSave = {
            feature_request: "",
            requirements: selections,
            referenceComponents: referenceComponents,
        };

        localStorage.setItem("dev_requirements", JSON.stringify(dataToSave, null, 2));
        console.log("✅ Saved requirements with reference components:", dataToSave);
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
            } else {
                selections = [];
            }
        } catch (e) {
            console.error("Error loading selections:", e);
            selections = [];
        }
    }

    loadSelections();

    const clearSelections = () => {
        selections = [];
        saveSelections();
        updateCount();
    };

    function getReactComponentName(node) {
        if (!node) return "Unknown";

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

        let current = node;
        let depth = 0;
        while (current && depth < 5) {
            const dataComponent = current.getAttribute("data-component");
            if (dataComponent) return dataComponent;

            const className = current.className;
            if (className && typeof className === 'string') {
                const componentClass = className.split(' ').find(cls =>
                    cls.includes('component') || cls.includes('Component') ||
                    cls.includes('container') || cls.includes('Container') ||
                    cls.includes('page') || cls.includes('Page') ||
                    cls.includes('section') || cls.includes('Section') ||
                    cls.includes('header') || cls.includes('Header') ||
                    cls.includes('footer') || cls.includes('Footer') ||
                    cls.includes('nav') || cls.includes('Nav')
                );
                if (componentClass) return componentClass;
            }

            const id = current.id;
            if (id) return id;

            const tagName = current.tagName?.toLowerCase();
            const textContent = current.textContent?.trim();
            if (tagName && textContent && textContent.length > 0) {
                if (['h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'button', 'a', 'form', 'input', 'textarea'].includes(tagName)) {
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
                    c && c.length > 2 && !c.includes('hover') && !c.includes('active')
                ).slice(0, 2);
                if (validClasses.length > 0) {
                    selector += `.${validClasses.join('.')}`;
                }
            }

            stack.unshift(selector);
            current = current.parentElement;

            if (stack.length >= 6) break;
        }

        return stack.join(" > ");
    }

    function highlightElement(el) {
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
            zIndex: 999999,
            backgroundColor: "rgba(0, 255, 0, 0.1)",
            boxShadow: "0 0 0 9999px rgba(0, 0, 0, 0.2)"
        });
        document.body.appendChild(box);
        setTimeout(() => box.remove(), 1500);
        return box;
    }

    function getElementTextContent(el) {
        if (!el) return "";
        const text = el.textContent?.trim() || "";
        if (text) return text.substring(0, 100);

        const childrenWithText = Array.from(el.children || []).find(child =>
            child.textContent?.trim().length > 0
        );
        return childrenWithText?.textContent?.trim().substring(0, 100) || "No text content";
    }

    function createDefaultAppComponent() {
        const defaultAppCode = `import React from 'react';\nimport { BrowserRouter as Router, Routes, Route } from 'react-router-dom';\n\nfunction App() {\n  return (\n    <Router>\n      <Routes>\n        <Route path="/" element={<div>Home Page</div>} />\n        <Route path="/contact" element={<div>Contact Page</div>} />\n      </Routes>\n    </Router>\n  );\n}\n\nexport default App;`;

        const defaultAppText = "Complete React App with routing";

        referenceComponents['App'] = {
            name: 'App',
            text: defaultAppText,
            appCode: defaultAppCode,
            description: "Main App component",
            timestamp: new Date().toISOString()
        };

        const hasAppRequirement = selections.some(req => req.component === 'App');
        if (!hasAppRequirement) {
            selections.push({
                component: 'App',
                text: defaultAppText,
                requirement: 'Update App.js routing configuration as needed for new features',
                referenceComponent: 'App',
                appCode: defaultAppCode,
                isNewComponent: false
            });
        }

        saveReferenceComponents();
        saveSelections();
        updateCount();

        console.log("✅ Added default App component to references and requirements");
        return true;
    }

    function parseFeatureDetails(featureDetails) {
        if (!featureDetails || !featureDetails.trim()) return {};

        try {
            let cleanedDetails = featureDetails.trim();

            if (cleanedDetails.includes('{') && cleanedDetails.includes('}')) {
                try {
                    return JSON.parse(cleanedDetails);
                } catch (e) {
                    console.log("❌ JSON parse failed, trying to fix formatting...");

                    cleanedDetails = cleanedDetails
                        .replace(/"\s*:\s*"/g, '": "')
                        .replace(/,\s*"/g, ', "')
                        .replace(/",\s*"/g, '", "')
                        .replace(/"\s*}/g, '"}')
                        .replace(/{\s*"/g, '{"');

                    try {
                        return JSON.parse(cleanedDetails);
                    } catch (e2) {
                        console.log("❌ Fixed JSON parse also failed, using fallback");
                    }
                }
            }

            return {
                description: featureDetails
            };
        } catch (error) {
            console.error("❌ Feature details parsing error:", error);
            return {
                description: featureDetails
            };
        }
    }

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

    // ===== Enhanced Input Box with Children as Reference Components =====
    function showInputBox(x, y, target, componentName, domPath) {
        if (activeInputBox) {
            activeInputBox.remove();
            activeInputBox = null;
        }

        const isReference = referenceComponents[componentName];
        const elementText = getElementTextContent(target);
        const componentDetails = getComponentDetails(target);
        const childComponents = componentDetails.childComponentsDetails || [];

        const box = document.createElement("div");
        box.className = "dev-input-box";
        Object.assign(box.style, {
            position: "fixed",
            left: `${Math.min(x + 10, window.innerWidth - 550)}px`,
            top: `${Math.min(y + 10, window.innerHeight - 550)}px`,
            background: "rgba(25, 25, 35, 0.98)",
            color: "#fff",
            padding: "15px",
            borderRadius: "8px",
            zIndex: 1000000,
            width: "530px",
            fontFamily: "system-ui, sans-serif",
            fontSize: "14px",
            boxShadow: "0 8px 25px rgba(0,0,0,0.5)",
            border: "1px solid #444",
            backdropFilter: "blur(10px)",
            cursor: "move"
        });

        const detailsHTML = `
            <div style="background: rgba(0,224,255,0.1); padding: 10px; border-radius: 6px; margin-bottom: 12px; border-left: 3px solid #00e0ff;">
                <div style="font-size: 11px; color: #00e0ff; font-weight: bold; margin-bottom: 6px;">📋 COMPONENT DETAILS</div>
                <div style="display: grid; grid-template-columns: 1fr 1fr; gap: 4px; font-size: 11px;">
                    <div><span style="color: #888;">Tag:</span> ${componentDetails.tagName || 'N/A'}</div>
                    <div><span style="color: #888;">ID:</span> ${componentDetails.id || 'None'}</div>
                    ${componentDetails.rect ? `
                        <div><span style="color: #888;">Size:</span> ${componentDetails.rect.width}×${componentDetails.rect.height}px</div>
                        <div><span style="color: #888;">Position:</span> ${componentDetails.rect.left},${componentDetails.rect.top}</div>
                    ` : ''}
                    ${componentDetails.parentComponent ? `
                        <div><span style="color: #888;">Parent:</span> ${componentDetails.parentComponent}</div>
                    ` : ''}
                    ${childComponents.length > 0 ? `
                        <div><span style="color: #888;">Children:</span> ${childComponents.length}</div>
                    ` : ''}
                    ${Object.keys(componentDetails.ariaAttributes).length > 0 ? `
                        <div><span style="color: #888;">ARIA:</span> ${Object.keys(componentDetails.ariaAttributes).length} attr</div>
                    ` : ''}
                    ${Object.keys(componentDetails.reactProps).length > 0 ? `
                        <div><span style="color: #888;">Props:</span> ${Object.keys(componentDetails.reactProps).length}</div>
                    ` : ''}
                    ${componentDetails.reactState.hasState ? `
                        <div><span style="color: #888;">State:</span> Yes</div>
                    ` : ''}
                </div>
            </div>
        `;

        const childrenHTML = childComponents.length > 0 ? `
            <div style="background: rgba(255,170,0,0.1); padding: 10px; border-radius: 6px; margin-bottom: 12px; border-left: 3px solid #ffaa00;">
                <div style="font-size: 11px; color: #ffaa00; font-weight: bold; margin-bottom: 6px;">🧩 CHILD COMPONENTS</div>
                <div style="max-height: 120px; overflow-y: auto;">
                    ${childComponents.map((child, index) => `
                        <div style="display: flex; justify-content: space-between; align-items: center; padding: 4px 0; border-bottom: 1px solid rgba(255,255,255,0.1);">
                            <div style="flex: 1;">
                                <div style="font-size: 11px; color: #ffaa00; font-weight: bold;">${child.name}</div>
                                <div style="font-size: 10px; color: #888;">
                                    ${child.tagName}${child.className ? ` .${child.className.split(' ')[0]}` : ''}${child.id ? ` #${child.id}` : ''}
                                </div>
                            </div>
                            <button class="add-child-reference" data-child-name="${child.name}" style="
                                background: #ffaa00;
                                color: #000;
                                border: none;
                                padding: 2px 6px;
                                border-radius: 3px;
                                cursor: pointer;
                                font-size: 9px;
                                font-weight: bold;
                            ">+ Ref</button>
                        </div>
                    `).join('')}
                </div>
            </div>
        ` : '';

        const selectedReferencesHTML = `
            <div style="margin-bottom: 12px;">
                <div style="font-size: 12px; color: #aaa; margin-bottom: 6px;">Selected Reference Components:</div>
                <div id="selectedReferences" style="min-height: 40px; border: 1px dashed #555; border-radius: 6px; padding: 8px; background: rgba(255,255,255,0.05);">
                    <div style="color: #666; text-align: center; font-size: 11px; padding: 10px;">
                        No reference components selected yet
                    </div>
                </div>
            </div>
        `;

        box.innerHTML = `
            <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 10px; cursor: move;">
                <b style="color: #00e0ff; font-size: 15px;">${componentName}</b>
                <div style="display: flex; align-items: center; gap: 8px;">
                    <span style="font-size: 11px; color: #888; background: ${isReference ? '#ffaa00' : 'transparent'}; padding: 2px 6px; border-radius: 10px;">
                        ${isReference ? '⭐ Reference' : ''}
                    </span>
                    <button id="closeBox" style="
                        background: none;
                        border: none;
                        color: #fff;
                        font-size: 18px;
                        cursor: pointer;
                        padding: 0;
                        width: 24px;
                        height: 24px;
                        display: flex;
                        align-items: center;
                        justify-content: center;
                        border-radius: 4px;
                        transition: background 0.2s;
                    " title="Close">×</button>
                </div>
            </div>
            
            ${detailsHTML}
            ${childrenHTML}
            
            <div style="font-size: 11px; color: #aaa; margin-bottom: 8px; background: rgba(0,0,0,0.3); padding: 6px; border-radius: 4px; word-break: break-all;">
                ${domPath}
            </div>
            
            ${elementText ? `<div style="font-size: 12px; color: #ccc; margin-bottom: 8px; padding: 8px; background: rgba(255,255,255,0.05); border-radius: 4px; border-left: 3px solid #666;">
                📝 "${elementText}"
            </div>` : ''}
            
            <div style="margin-bottom: 8px;">
                <label style="display: block; font-size: 12px; color: #aaa; margin-bottom: 4px;">Feature Request (Global)</label>
                <input type="text" id="featureRequest" placeholder="Overall feature description..." value="${globalFeatureRequest}" style="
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
            
            <div style="margin-bottom: 8px;">
                <label style="display: block; font-size: 12px; color: #aaa; margin-bottom: 4px;">Feature Details (Global - Use valid JSON)</label>
                <textarea id="featureDetails" placeholder='{"name": "Feature Name", "description": "Feature description", "fields": ["field1", "field2"]}' style="
                    width: 100%; 
                    padding: 8px;
                    border: 1px solid #555; 
                    border-radius: 4px;
                    outline: none; 
                    resize: vertical; 
                    height: 60px; 
                    font-size: 13px; 
                    background: #1a1a2a; 
                    color: #fff;
                    font-family: inherit;
                ">${globalFeatureDetails}</textarea>
            </div>

            ${selectedReferencesHTML}
            
            <textarea 
                id="componentRequirement"
                placeholder="Describe what should be changed or added to this component..." 
                style="
                    width: 100%; 
                    margin: 8px 0; 
                    padding: 12px;
                    border: 1px solid #555; 
                    border-radius: 6px;
                    outline: none; 
                    resize: vertical; 
                    height: 80px; 
                    font-size: 14px; 
                    background: #1a1a2a; 
                    color: #fff;
                    font-family: inherit;
                    transition: border-color 0.2s;
                "
            ></textarea>
            
            <div style="display: flex; justify-content: space-between; align-items: center; margin-top: 12px;">
                <div>
                    <button id="referenceToggle" style="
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
                    </button>
                </div>
                <div>
                    <button id="cancelBtn" style="
                        padding: 8px 16px;
                        background: #666;
                        border: none;
                        border-radius: 4px;
                        cursor: pointer;
                        color: #fff;
                        margin-right: 8px;
                        font-size: 13px;
                    ">Cancel</button>
                    <button id="saveBtn" style="
                        padding: 8px 16px;
                        background: #00e0ff;
                        border: none;
                        border-radius: 4px;
                        cursor: pointer;
                        color: #000;
                        font-weight: bold;
                        font-size: 13px;
                    ">💾 Save</button>
                </div>
            </div>
        `;

        document.body.appendChild(box);
        activeInputBox = box;

        const textarea = box.querySelector("#componentRequirement");
        textarea.focus();

        let selectedReferences = new Set();

        function updateSelectedReferencesDisplay() {
            const selectedRefsContainer = box.querySelector("#selectedReferences");
            selectedRefsContainer.innerHTML = '';

            if (selectedReferences.size === 0) {
                selectedRefsContainer.innerHTML = `
                    <div style="color: #666; text-align: center; font-size: 11px; padding: 10px;">
                        No reference components selected yet
                    </div>
                `;
                return;
            }

            const refsList = document.createElement("div");
            refsList.style.display = "flex";
            refsList.style.flexWrap = "wrap";
            refsList.style.gap = "6px";

            selectedReferences.forEach(ref => {
                const refChip = document.createElement("div");
                refChip.style.cssText = `
                    display: flex;
                    align-items: center;
                    gap: 4px;
                    background: rgba(255,170,0,0.2);
                    border: 1px solid #ffaa00;
                    border-radius: 12px;
                    padding: 2px 8px;
                    font-size: 10px;
                    color: #ffaa00;
                `;

                refChip.innerHTML = `
                    <span>${ref}</span>
                    <button class="remove-ref" data-ref="${ref}" style="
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

            selectedRefsContainer.querySelectorAll(".remove-ref").forEach(btn => {
                btn.addEventListener("click", (e) => {
                    const refToRemove = e.target.closest("button").getAttribute("data-ref");
                    selectedReferences.delete(refToRemove);
                    updateSelectedReferencesDisplay();
                });
            });
        }

        box.querySelectorAll(".add-child-reference").forEach(btn => {
            btn.addEventListener("click", (e) => {
                const childName = e.target.getAttribute("data-child-name");
                if (!selectedReferences.has(childName)) {
                    selectedReferences.add(childName);
                    updateSelectedReferencesDisplay();
                    showNotification(`✅ Added ${childName} as reference component`, "success");
                }
            });
        });

        // ===== Draggable functionality =====
        let isDragging = false;
        let currentX;
        let currentY;
        let initialX;
        let initialY;
        let xOffset = 0;
        let yOffset = 0;

        function dragStart(e) {
            if (e.target.tagName === 'INPUT' || e.target.tagName === 'TEXTAREA' || e.target.tagName === 'BUTTON') {
                return;
            }

            initialX = e.clientX - xOffset;
            initialY = e.clientY - yOffset;

            if (e.target === box || e.target.closest('div[style*="cursor: move"]')) {
                isDragging = true;
            }
        }

        function dragEnd(e) {
            initialX = currentX;
            initialY = currentY;
            isDragging = false;
        }

        function drag(e) {
            if (isDragging) {
                e.preventDefault();
                currentX = e.clientX - initialX;
                currentY = e.clientY - initialY;

                xOffset = currentX;
                yOffset = currentY;

                setTranslate(currentX, currentY, box);
            }
        }

        function setTranslate(xPos, yPos, el) {
            el.style.transform = `translate3d(${xPos}px, ${yPos}px, 0)`;
        }

        box.addEventListener("mousedown", dragStart);
        document.addEventListener("mouseup", dragEnd);
        document.addEventListener("mousemove", drag);

        // Event handlers
        box.querySelector("#saveBtn").onclick = () => {
            const requirementText = textarea.value.trim();
            const featureRequest = box.querySelector("#featureRequest").value.trim();
            const featureDetails = box.querySelector("#featureDetails").value.trim();

            if (!requirementText) {
                showNotification("Please describe the requirement", "warning");
                return;
            }

            globalFeatureRequest = featureRequest;
            globalFeatureDetails = featureDetails;
            localStorage.setItem("dev_global_feature_request", globalFeatureRequest);
            localStorage.setItem("dev_global_feature_details", globalFeatureDetails);

            const referenceComponentsArray = Array.from(selectedReferences).map(refName => {
                const childComponent = childComponents.find(child => child.name === refName);
                if (childComponent) {
                    return {
                        name: refName,
                        description: `Child component: ${refName}`,
                        type: 'child',
                        tagName: childComponent.tagName,
                        className: childComponent.className,
                        textContent: childComponent.textContent
                    };
                } else {
                    return {
                        name: refName,
                        description: `Reference component: ${refName}`,
                        type: 'reference'
                    };
                }
            });

            selections.push({
                component: componentName,
                text: elementText,
                requirement: requirementText,
                referenceComponent: isReference ? componentName : null,
                reference_components: referenceComponentsArray,
                isNewComponent: false,
                componentDetails: componentDetails
            });

            saveSelections();
            updateCount();

            box.removeEventListener("mousedown", dragStart);
            document.removeEventListener("mouseup", dragEnd);
            document.removeEventListener("mousemove", drag);

            box.remove();
            activeInputBox = null;
            showNotification(`✅ Requirement saved for ${componentName} with ${referenceComponentsArray.length} reference components`, "success");
        };

        box.querySelector("#referenceToggle").onclick = () => {
            let referenceData = {
                name: componentName,
                text: elementText,
                description: `Reference component: ${componentName}`,
                timestamp: new Date().toISOString(),
                componentDetails: componentDetails
            };

            if (referenceComponents[componentName]) {
                delete referenceComponents[componentName];
                showNotification(`❌ ${componentName} removed as reference`, "info");
            } else {
                referenceComponents[componentName] = referenceData;
                showNotification(`⭐ ${componentName} set as reference component`, "success");
            }
            saveReferenceComponents();

            box.removeEventListener("mousedown", dragStart);
            document.removeEventListener("mouseup", dragEnd);
            document.removeEventListener("mousemove", drag);

            box.remove();
            activeInputBox = null;
        };

        box.querySelector("#cancelBtn").onclick = () => {
            box.removeEventListener("mousedown", dragStart);
            document.removeEventListener("mouseup", dragEnd);
            document.removeEventListener("mousemove", drag);

            box.remove();
            activeInputBox = null;
        };

        box.querySelector("#closeBox").onclick = () => {
            box.removeEventListener("mousedown", dragStart);
            document.removeEventListener("mouseup", dragEnd);
            document.removeEventListener("mousemove", drag);

            box.remove();
            activeInputBox = null;
        };

        const closeBtn = box.querySelector("#closeBox");
        closeBtn.onmouseenter = () => {
            closeBtn.style.background = "rgba(255,255,255,0.2)";
        };
        closeBtn.onmouseleave = () => {
            closeBtn.style.background = "none";
        };

        updateSelectedReferencesDisplay();
    }

    // ===== Enhanced New Component Modal with Context Detection =====
    function showNewComponentModal(clickedElement = null) {
        if (activeModal) return;
        activeModal = "new_component";

        document.querySelectorAll(".dev-modal-overlay").forEach((el) => el.remove());

        const overlay = document.createElement("div");
        overlay.className = "dev-modal-overlay";
        Object.assign(overlay.style, {
            position: "fixed",
            top: 0,
            left: 0,
            width: "100%",
            height: "100%",
            background: "rgba(0,0,0,0.75)",
            zIndex: 1000000,
            display: "flex",
            justifyContent: "center",
            alignItems: "center",
        });

        const modal = document.createElement("div");
        modal.className = "dev-new-component-modal";
        Object.assign(modal.style, {
            background: "#1a1a2a",
            color: "#fff",
            padding: "25px",
            borderRadius: "12px",
            width: "800px",
            maxHeight: "90%",
            overflowY: "auto",
            border: "1px solid #444",
        });

        let contextInfo = null;
        let suggestedReferences = new Set(["App"]);

        if (clickedElement) {
            const bestComponent = getBestComponentForClick(clickedElement);
            if (bestComponent) {
                contextInfo = bestComponent.details;

                if (contextInfo.parentComponent) {
                    suggestedReferences.add(contextInfo.parentComponent);
                }

                contextInfo.childComponentsDetails?.forEach(child => {
                    suggestedReferences.add(child.name);
                });

                contextInfo.siblingComponents?.forEach(sibling => {
                    suggestedReferences.add(sibling.name);
                });
            }
        }

        modal.innerHTML = `
            <h3 style="color: #00ff88; margin-bottom: 20px; display: flex; align-items: center; gap: 10px;">
                <span>🆕</span>
                <span>Create New Component</span>
                ${contextInfo ? `<span style="font-size: 12px; color: #00e0ff; background: rgba(0,224,255,0.1); padding: 4px 8px; border-radius: 10px;">Context Detected</span>` : ''}
            </h3>

            ${contextInfo ? `
            <div style="background: rgba(0,224,255,0.1); padding: 15px; border-radius: 8px; margin-bottom: 15px; border-left: 4px solid #00e0ff;">
                <div style="font-size: 12px; color: #00e0ff; font-weight: bold; margin-bottom: 8px;">🎯 Click Context Analysis</div>
                <div style="display: grid; grid-template-columns: 1fr 1fr; gap: 8px; font-size: 11px;">
                    <div><span style="color: #888;">Clicked Component:</span> ${contextInfo.name}</div>
                    <div><span style="color: #888;">Tag:</span> ${contextInfo.tagName || 'N/A'}</div>
                    ${contextInfo.parentComponent ? `
                        <div><span style="color: #888;">Parent:</span> ${contextInfo.parentComponent}</div>
                    ` : ''}
                    ${contextInfo.childComponentsDetails?.length > 0 ? `
                        <div><span style="color: #888;">Children:</span> ${contextInfo.childComponentsDetails.length}</div>
                    ` : ''}
                    ${contextInfo.siblingComponents?.length > 0 ? `
                        <div><span style="color: #888;">Siblings:</span> ${contextInfo.siblingComponents.length}</div>
                    ` : ''}
                </div>
            </div>
            ` : ''}

            <div style="display: grid; grid-template-columns: 1fr 1fr; gap: 15px; margin-bottom: 15px;">
                <div>
                    <label style="display:block; font-size:13px; color:#ccc; margin-bottom:5px;">Component Name *</label>
                    <input id="newComponentName" style="width:100%; padding:10px; border-radius:6px; border:1px solid #555; background:#2a2a3a; color:#fff; font-size:14px;" placeholder="e.g. ProductList" />
                </div>
                <div>
                    <label style="display:block; font-size:13px; color:#ccc; margin-bottom:5px;">Component Type *</label>
                    <select id="newComponentType" style="width:100%; padding:10px; border-radius:6px; border:1px solid #555; background:#2a2a3a; color:#fff; font-size:14px;">
                        <option value="component">Component</option>
                        <option value="page">Page</option>
                        <option value="layout">Layout</option>
                        <option value="context">Context</option>
                        <option value="hook">Hook</option>
                        <option value="util">Utility</option>
                    </select>
                </div>
            </div>

            <div style="margin-bottom: 15px;">
                <label style="display:block; font-size:13px; color:#ccc; margin-bottom:5px;">Requirement / Description *</label>
                <textarea id="newComponentRequirement" rows="4" style="width:100%; padding:10px; border-radius:6px; border:1px solid #555; background:#2a2a3a; color:#fff; resize:vertical; font-size:14px;" placeholder="Describe what this component should do..."></textarea>
            </div>

            <div style="margin-bottom: 15px;">
                <div style="display: flex; justify-content: between; align-items: center; margin-bottom: 8px;">
                    <label style="font-size:13px; color:#ccc;">Reference Components</label>
                    <span style="font-size:11px; color:#888; margin-left: auto;">App is included by default</span>
                </div>
                
                <div style="display: grid; grid-template-columns: 1fr auto; gap: 10px; margin-bottom: 10px;">
                    <select id="availableReferences" style="padding:8px; border-radius:6px; border:1px solid #555; background:#2a2a3a; color:#fff; font-size:13px;">
                        <option value="">Select a reference component...</option>
                    </select>
                    <button id="addReference" style="padding:8px 12px; background:#00e0ff; color:#000; border:none; border-radius:6px; cursor:pointer; font-weight:bold; white-space:nowrap;">Add Reference</button>
                </div>
                
                <div id="selectedReferences" style="min-height: 40px; border: 1px dashed #555; border-radius: 6px; padding: 10px; background: rgba(255,255,255,0.05);">
                    <div style="color: #666; text-align: center; font-size: 12px; padding: 10px;">
                        No reference components selected. App will be included by default.
                    </div>
                </div>

                ${contextInfo ? `
                <div style="margin-top: 10px;">
                    <div style="font-size: 12px; color: #00e0ff; margin-bottom: 6px;">💡 Suggested References (from click context):</div>
                    <div id="suggestedReferences" style="display: flex; flex-wrap: wrap; gap: 6px;"></div>
                </div>
                ` : ''}
            </div>

            <div id="referenceDescriptionsContainer" style="margin-bottom:20px;"></div>

            <div style="display: flex; justify-content: space-between; align-items: center; margin-top: 25px; padding-top: 20px; border-top: 1px solid #444;">
                <div style="font-size: 12px; color: #888;">
                    * Required fields
                </div>
                <div style="display: flex; gap: 10px;">
                    <button id="cancelNewComponent" style="padding:10px 20px; background:#555; color:#fff; border:none; border-radius:6px; cursor:pointer; font-size:13px;">Cancel</button>
                    <button id="saveNewComponent" style="padding:10px 20px; background:#00ff88; color:#000; border:none; border-radius:6px; font-weight:bold; cursor:pointer; font-size:13px;">💾 Save New Component</button>
                </div>
            </div>
        `;

        overlay.appendChild(modal);
        document.body.appendChild(overlay);

        const availableRefsSelect = modal.querySelector("#availableReferences");
        const addRefButton = modal.querySelector("#addReference");
        const selectedRefsContainer = modal.querySelector("#selectedReferences");
        const refDescContainer = modal.querySelector("#referenceDescriptionsContainer");
        const suggestedRefsContainer = modal.querySelector("#suggestedReferences");

        const availableRefs = Object.keys(referenceComponents).filter(ref => ref !== 'App');

        availableRefs.forEach((ref) => {
            const opt = document.createElement("option");
            opt.value = ref;
            opt.textContent = ref;
            availableRefsSelect.appendChild(opt);
        });

        let selectedReferences = new Set(["App"]);

        if (contextInfo && suggestedRefsContainer) {
            suggestedReferences.forEach(ref => {
                if (ref !== "App" && !selectedReferences.has(ref)) {
                    const suggestionChip = document.createElement("div");
                    suggestionChip.style.cssText = `
                        display: flex;
                        align-items: center;
                        gap: 6px;
                        background: rgba(0,224,255,0.2);
                        border: 1px solid #00e0ff;
                        border-radius: 12px;
                        padding: 4px 10px;
                        font-size: 11px;
                        color: #00e0ff;
                        cursor: pointer;
                        transition: all 0.2s;
                    `;

                    suggestionChip.innerHTML = `
                        <span>${ref}</span>
                        <button class="add-suggestion" data-ref="${ref}" style="
                            background: #00e0ff;
                            color: #000;
                            border: none;
                            padding: 2px 6px;
                            border-radius: 8px;
                            cursor: pointer;
                            font-size: 10px;
                            font-weight: bold;
                        ">+ Add</button>
                    `;

                    suggestionChip.addEventListener("mouseenter", () => {
                        suggestionChip.style.background = "rgba(0,224,255,0.3)";
                    });
                    suggestionChip.addEventListener("mouseleave", () => {
                        suggestionChip.style.background = "rgba(0,224,255,0.2)";
                    });

                    suggestedRefsContainer.appendChild(suggestionChip);
                }
            });

            suggestedRefsContainer.querySelectorAll(".add-suggestion").forEach(btn => {
                btn.addEventListener("click", (e) => {
                    e.stopPropagation();
                    const ref = e.target.getAttribute("data-ref");
                    if (!selectedReferences.has(ref)) {
                        selectedReferences.add(ref);
                        updateSelectedReferencesDisplay();
                        updateReferenceDescriptions();
                        showNotification(`✅ Added ${ref} as reference component`, "success");
                        e.target.closest("div").remove();
                    }
                });
            });
        }

        addRefButton.addEventListener("click", () => {
            const selectedRef = availableRefsSelect.value;
            if (selectedRef && !selectedReferences.has(selectedRef)) {
                selectedReferences.add(selectedRef);
                updateSelectedReferencesDisplay();
                updateReferenceDescriptions();
            }
        });

        function updateSelectedReferencesDisplay() {
            selectedRefsContainer.innerHTML = '';

            if (selectedReferences.size === 0) {
                selectedRefsContainer.innerHTML = `
                    <div style="color: #666; text-align: center; font-size: 12px; padding: 10px;">
                        No reference components selected. App will be included by default.
                    </div>
                `;
                return;
            }

            const refsList = document.createElement("div");
            refsList.style.display = "flex";
            refsList.style.flexWrap = "wrap";
            refsList.style.gap = "8px";

            selectedReferences.forEach(ref => {
                const refChip = document.createElement("div");
                refChip.style.cssText = `
                    display: flex;
                    align-items: center;
                    gap: 6px;
                    background: rgba(255,170,0,0.2);
                    border: 1px solid #ffaa00;
                    border-radius: 16px;
                    padding: 4px 10px;
                    font-size: 12px;
                    color: #ffaa00;
                `;

                refChip.innerHTML = `
                    <span>${ref}</span>
                    <button class="remove-ref" data-ref="${ref}" style="
                        background: none;
                        border: none;
                        color: #ffaa00;
                        cursor: pointer;
                        font-size: 14px;
                        padding: 0;
                        width: 16px;
                        height: 16px;
                        display: flex;
                        align-items: center;
                        justify-content: center;
                        border-radius: 50%;
                    ">×</button>
                `;

                refsList.appendChild(refChip);
            });

            selectedRefsContainer.appendChild(refsList);

            selectedRefsContainer.querySelectorAll(".remove-ref").forEach(btn => {
                btn.addEventListener("click", (e) => {
                    const refToRemove = e.target.closest("button").getAttribute("data-ref");
                    if (refToRemove !== "App") {
                        selectedReferences.delete(refToRemove);
                        updateSelectedReferencesDisplay();
                        updateReferenceDescriptions();
                    } else {
                        showNotification("⚠️ App component cannot be removed", "warning");
                    }
                });
            });
        }

        function updateReferenceDescriptions() {
            refDescContainer.innerHTML = '';

            if (selectedReferences.size === 0) return;

            const header = document.createElement("div");
            header.style.cssText = `
                font-size: 14px;
                color: #ffaa00;
                font-weight: bold;
                margin-bottom: 10px;
                padding-bottom: 5px;
                border-bottom: 1px solid #444;
            `;
            header.textContent = "Reference Component Descriptions";
            refDescContainer.appendChild(header);

            selectedReferences.forEach(ref => {
                let defaultDescription = `Reference component: ${ref}`;

                if (ref === "App") {
                    defaultDescription = "Main application component that will import and use this component";
                } else if (contextInfo) {
                    if (ref === contextInfo.name) {
                        defaultDescription = `Clicked component that inspired this new component`;
                    } else if (ref === contextInfo.parentComponent) {
                        defaultDescription = `Parent component that will contain this new component`;
                    } else if (contextInfo.childComponentsDetails?.some(child => child.name === ref)) {
                        defaultDescription = `Child component that this new component might interact with`;
                    } else if (contextInfo.siblingComponents?.some(sibling => sibling.name === ref)) {
                        defaultDescription = `Sibling component that shares similar context`;
                    }
                }

                const refDiv = document.createElement("div");
                refDiv.style.marginBottom = "15px";
                refDiv.innerHTML = `
                    <label style="display:block; font-size:13px; color:#ccc; margin-bottom:5px;">
                        <span style="color: #ffaa00;">⭐</span> ${ref}
                        ${ref === "App" ? '<span style="color: #00ff88; font-size: 10px; margin-left: 8px;">(Required)</span>' : ''}
                    </label>
                    <textarea data-ref="${ref}" rows="2" style="width:100%; padding:8px; border-radius:6px; border:1px solid #555; background:#2a2a3a; color:#fff; resize:vertical; font-size:13px;" 
                        placeholder="Describe how ${ref} component relates to this new component...">${referenceComponents[ref]?.description || defaultDescription}</textarea>
                `;
                refDescContainer.appendChild(refDiv);
            });
        }

        const closeModal = () => {
            overlay.remove();
            activeModal = null;
        };

        const saveHandler = (e) => {
            e.stopPropagation();

            const name = modal.querySelector("#newComponentName").value.trim();
            const type = modal.querySelector("#newComponentType").value;
            const req = modal.querySelector("#newComponentRequirement").value.trim();

            if (!name || !req) {
                alert("Please enter component name and requirement");
                return;
            }

            const allRefs = Array.from(selectedReferences);
            const reqReferenceComponents = [];

            allRefs.forEach(ref => {
                const textarea = refDescContainer.querySelector(`textarea[data-ref="${ref}"]`);
                const description = textarea ? textarea.value.trim() :
                    (ref === "App" ? "Main application component" : `Reference for ${ref} component`);

                const refComponent = {
                    name: ref,
                    description: description,
                    ...(referenceComponents[ref] || {})
                };

                reqReferenceComponents.push(refComponent);

                if (!referenceComponents[ref]) {
                    referenceComponents[ref] = refComponent;
                } else {
                    referenceComponents[ref].description = description;
                }
            });

            const newReq = {
                component: name,
                componentType: type || "component",
                requirement: req,
                reference_components: reqReferenceComponents,
                isNewComponent: true,
                context: contextInfo ? {
                    clickedComponent: contextInfo.name,
                    parentComponent: contextInfo.parentComponent,
                    childComponents: contextInfo.childComponents,
                    siblingComponents: contextInfo.siblingComponents?.map(s => s.name) || []
                } : null,
                timestamp: new Date().toISOString()
            };

            selections.push(newReq);

            const dataToSave = {
                feature_request: globalFeatureRequest,
                feature_details: globalFeatureDetails,
                requirements: selections,
                referenceComponents: referenceComponents,
            };

            localStorage.setItem("dev_requirements", JSON.stringify(dataToSave, null, 2));
            saveReferenceComponents();

            closeModal();

            updateCount();
            showNotification(`✅ New component "${name}" created with ${reqReferenceComponents.length} reference components`, "success");

            setTimeout(() => {
                showReviewModal();
            }, 500);
        };

        const cancelHandler = (e) => {
            e.stopPropagation();
            closeModal();
        };

        modal.querySelector("#saveNewComponent").addEventListener("click", saveHandler);
        modal.querySelector("#cancelNewComponent").addEventListener("click", cancelHandler);

        overlay.addEventListener("click", (e) => {
            if (e.target === overlay) {
                closeModal();
            }
        });

        modal.addEventListener("click", (e) => {
            e.stopPropagation();
        });

        const escapeHandler = (e) => {
            if (e.key === "Escape") {
                closeModal();
                document.removeEventListener("keydown", escapeHandler);
            }
        };
        document.addEventListener("keydown", escapeHandler);

        overlay.addEventListener("click", (e) => {
            if (e.target === overlay) {
                document.removeEventListener("keydown", escapeHandler);
                closeModal();
            }
        });

        updateSelectedReferencesDisplay();
        updateReferenceDescriptions();

        modal.querySelector("#newComponentName").focus();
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
            
            <div style="display: flex; align-items: center; gap: 8px; margin-bottom: 12px; padding: 8px; background: rgba(255,255,255,0.05); border-radius: 6px;">
                <span style="font-size: 12px; color: #aaa;">Mode:</span>
                <button id="toggleMode" style="
                    padding: 6px 12px;
                    background: ${isNewComponentMode ? '#00ff88' : '#444'};
                    border: none;
                    border-radius: 4px;
                    cursor: pointer;
                    color: ${isNewComponentMode ? '#000' : '#fff'};
                    font-size: 11px;
                    font-weight: bold;
                    flex: 1;
                ">
                    ${isNewComponentMode ? '🆕 New Component' : '✏️ Edit Existing'}
                </button>
            </div>
            
            <div style="display: flex; gap: 8px; flex-wrap: wrap;">
                <button id="reviewBtn" title="Review requirements" style="flex: 1;">📝 Review</button>
                <button id="referencesBtn" title="Manage references" style="flex: 1;">⭐ Refs</button>
                <button id="sendBtn" title="Send to backend" style="flex: 1;">🚀 Send</button>
                <button id="clearBtn" title="Clear all" style="flex: 1;">🗑️ Clear</button>
            </div>
            
            ${isNewComponentMode ? `
            <div style="margin-top: 10px; font-size: 11px; color: #00ff88; text-align: center; padding: 6px; background: rgba(0,255,136,0.1); border-radius: 4px; border: 1px solid #00ff88;">
                🆕 New Component Mode: Click anywhere to add new component with context detection
            </div>
            ` : `
            <div style="margin-top: 10px; font-size: 11px; color: #888; text-align: center; padding: 6px; background: rgba(0,0,0,0.3); border-radius: 4px;">
                ✏️ Edit Mode: Ctrl+Click to modify existing components
            </div>
            `}
        `;

        document.body.appendChild(toolbar);

        toolbar.querySelectorAll("button").forEach(btn => {
            Object.assign(btn.style, {
                padding: "8px 12px",
                border: "none",
                borderRadius: "6px",
                background: "#444",
                color: "#fff",
                cursor: "pointer",
                fontSize: "12px",
                transition: "all 0.2s ease",
                fontWeight: "500"
            });

            btn.onmouseenter = () => {
                btn.style.background = "#555";
                btn.style.transform = "translateY(-1px)";
            };
            btn.onmouseleave = () => {
                btn.style.background = "#444";
                btn.style.transform = "translateY(0)";
            };
        });

        toolbar.querySelector("#sendBtn").style.background = "#00e0ff";
        toolbar.querySelector("#sendBtn").style.color = "#000";
        toolbar.querySelector("#referencesBtn").style.background = "#ffaa00";
        toolbar.querySelector("#referencesBtn").style.color = "#000";
        toolbar.querySelector("#toggleMode").style.background = isNewComponentMode ? "#00ff88" : "#444";
        toolbar.querySelector("#toggleMode").style.color = isNewComponentMode ? "#000" : "#fff";

        toolbar.querySelector("#reviewBtn").onclick = showReviewModal;
        toolbar.querySelector("#referencesBtn").onclick = showReferencesModal;
        toolbar.querySelector("#sendBtn").onclick = sendToBackend;
        toolbar.querySelector("#clearBtn").onclick = () => {
            if (selections.length > 0 || Object.keys(referenceComponents).length > 0) {
                if (confirm("Clear all requirements and references?")) {
                    clearSelections();
                    referenceComponents = {};
                    globalFeatureRequest = "";
                    globalFeatureDetails = "";
                    saveReferenceComponents();
                    updateCount();
                    showNotification("🧹 All requirements and references cleared", "info");
                }
            } else {
                showNotification("Nothing to clear", "info");
            }
        };

        toolbar.querySelector("#toggleMode").onclick = () => {
            isNewComponentMode = !isNewComponentMode;
            buildToolbar();
            showNotification(
                isNewComponentMode ? "🆕 New Component Mode: Click anywhere to add new component with context detection" : "✏️ Edit Mode: Ctrl+Click to modify existing components",
                "info"
            );
        };

        console.log("✅ Toolbar built successfully");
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

        document.querySelectorAll(".dev-modal-overlay").forEach(el => el.remove());

        const overlay = document.createElement("div");
        overlay.className = "dev-modal-overlay";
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
                
                <div style="background: rgba(255,255,255,0.05); padding: 15px; border-radius: 8px; margin-bottom: 15px;">
                    <div style="font-size: 14px; color: #00e0ff; margin-bottom: 8px; font-weight: bold;">Feature Request</div>
                    <div style="font-size: 13px; color: #ccc;">${globalFeatureRequest || "Not set"}</div>
                </div>
                
                <div style="background: rgba(255,255,255,0.05); padding: 15px; border-radius: 8px; margin-bottom: 15px;">
                    <div style="font-size: 14px; color: #00e0ff; margin-bottom: 8px; font-weight: bold;">Feature Details</div>
                    <div style="font-size: 13px; color: #ccc; white-space: pre-wrap;">${globalFeatureDetails || "Not set"}</div>
                </div>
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
            <div id="emptyState" style="text-align: center; padding: 40px; color: #666; background: rgba(255,255,255,0.05); border-radius: 8px;">
                <div style="font-size: 48px; margin-bottom: 10px;">📝</div>
                <div style="font-size: 16px; margin-bottom: 8px;">No requirements yet</div>
                <div style="font-size: 13px; color: #888;">Use the toolbar to add requirements</div>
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

        const newComponentsList = modal.querySelector("#newComponentsList");
        const existingComponentsList = modal.querySelector("#existingComponentsList");

        if (newComponents.length > 0) {
            newComponents.forEach((req, index) => {
                const reqElement = document.createElement("div");
                reqElement.style.cssText = `
                    background: rgba(0,255,136,0.1);
                    padding: 15px;
                    margin-bottom: 12px;
                    border-radius: 8px;
                    border-left: 4px solid #00ff88;
                    transition: background 0.2s;
                `;

                const refComponentsHTML = req.reference_components && req.reference_components.length > 0 ? `
                    <div style="margin-top: 8px;">
                        <div style="font-size: 11px; color: #ffaa00; font-weight: bold; margin-bottom: 4px;">Reference Components:</div>
                        <div style="display: flex; flex-wrap: wrap; gap: 6px;">
                            ${req.reference_components.map(ref => `
                                <span style="background: rgba(255,170,0,0.2); color: #ffaa00; padding: 2px 8px; border-radius: 10px; font-size: 10px; border: 1px solid #ffaa00;">
                                    ${ref.name}
                                </span>
                            `).join('')}
                        </div>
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
                    <div style="margin: 10px 0; font-size: 14px; line-height: 1.4; background: rgba(0,0,0,0.3); padding: 10px; border-radius: 4px;">
                        ${req.requirement}
                    </div>
                    ${refComponentsHTML}
                `;

                newComponentsList.appendChild(reqElement);
            });
        }

        if (existingComponents.length > 0) {
            existingComponents.forEach((req, index) => {
                const reqElement = document.createElement("div");
                reqElement.style.cssText = `
                    background: rgba(255,255,255,0.05);
                    padding: 15px;
                    margin-bottom: 12px;
                    border-radius: 8px;
                    border-left: 4px solid #00e0ff;
                    transition: background 0.2s;
                `;

                const componentDetailsHTML = req.componentDetails ? `
                    <div style="background: rgba(0,224,255,0.1); padding: 10px; border-radius: 4px; margin: 8px 0; font-size: 11px;">
                        <div style="color: #00e0ff; font-weight: bold; margin-bottom: 4px;">📋 Component Details:</div>
                        <div style="display: grid; grid-template-columns: 1fr 1fr; gap: 2px;">
                            <div><span style="color: #888;">Tag:</span> ${req.componentDetails.tagName || 'N/A'}</div>
                            <div><span style="color: #888;">Size:</span> ${req.componentDetails.rect ? `${req.componentDetails.rect.width}×${req.componentDetails.rect.height}px` : 'N/A'}</div>
                            <div><span style="color: #888;">Props:</span> ${Object.keys(req.componentDetails.reactProps || {}).length}</div>
                            <div><span style="color: #888;">State:</span> ${req.componentDetails.reactState?.hasState ? 'Yes' : 'No'}</div>
                        </div>
                    </div>
                ` : '';

                const refComponentsHTML = req.reference_components && req.reference_components.length > 0 ? `
                    <div style="margin-top: 8px;">
                        <div style="font-size: 11px; color: #ffaa00; font-weight: bold; margin-bottom: 4px;">Reference Components:</div>
                        <div style="display: flex; flex-wrap: wrap; gap: 6px;">
                            ${req.reference_components.map(ref => `
                                <span style="background: rgba(255,170,0,0.2); color: #ffaa00; padding: 2px 8px; border-radius: 10px; font-size: 10px; border: 1px solid #ffaa00;">
                                    ${ref.name}${ref.type === 'child' ? ' 🧩' : ''}
                                </span>
                            `).join('')}
                        </div>
                    </div>
                ` : '';

                reqElement.innerHTML = `
                    <div style="display: flex; justify-content: space-between; align-items: flex-start; margin-bottom: 8px;">
                        <div style="flex: 1;">
                            <b style="color: #00e0ff; font-size: 15px;">${req.component}</b>
                            <div style="display: flex; align-items: center; gap: 8px; margin-top: 4px;">
                                ${req.referenceComponent ?
                    `<span style="background: #ffaa00; color: #000; padding: 2px 6px; border-radius: 10px; font-size: 10px; font-weight: bold;">REFERENCE</span>` :
                    ''
                }
                            </div>
                        </div>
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
                    <div style="margin: 10px 0; font-size: 14px; line-height: 1.4; background: rgba(0,0,0,0.3); padding: 10px; border-radius: 4px;">
                        ${req.requirement}
                    </div>
                    ${componentDetailsHTML}
                    ${refComponentsHTML}
                    ${req.text ? `
                    <div style="font-size: 12px; color: #ccc; margin-bottom: 8px; padding: 6px; background: rgba(255,255,255,0.05); border-radius: 4px;">
                        📝 "${req.text}"
                    </div>
                    ` : ''}
                `;

                existingComponentsList.appendChild(reqElement);
            });
        }

        modal.querySelectorAll(".deleteReq").forEach(btn => {
            btn.onclick = (e) => {
                const index = parseInt(e.target.getAttribute("data-index"));
                if (confirm("Delete this requirement?")) {
                    selections.splice(index, 1);
                    saveSelections();
                    overlay.remove();
                    activeModal = null;
                    updateCount();
                    showReviewModal();
                }
            };
        });

        modal.querySelector("#exportJson").onclick = () => {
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
        };

        const closeModal = () => {
            overlay.remove();
            activeModal = null;
        };
        modal.querySelector("#closeReview").onclick = closeModal;
        modal.querySelector("#closeModal").onclick = closeModal;

        overlay.appendChild(modal);
        document.body.appendChild(overlay);

        overlay.onclick = (e) => {
            if (e.target === overlay) {
                closeModal();
            }
        };
    }

    function showReferencesModal() {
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

                const detailsHTML = ref.componentDetails ? `
                    <div style="font-size: 11px; color: #ccc; margin-top: 6px; padding: 6px; background: rgba(255,170,0,0.1); border-radius: 4px;">
                        <div>Tag: ${ref.componentDetails.tagName || 'N/A'} | Size: ${ref.componentDetails.rect ? `${ref.componentDetails.rect.width}×${ref.componentDetails.rect.height}px` : 'N/A'}</div>
                    </div>
                ` : '';

                refElement.innerHTML = `
                    <div style="display: flex; justify-content: space-between; align-items: flex-start;">
                        <div style="flex: 1;">
                            <b style="color: #ffaa00; font-size: 15px;">${refName}</b>
                            <div style="font-size: 12px; color: #ccc; margin-top: 4px;">
                                ${ref.description || "No description"}
                            </div>
                            ${detailsHTML}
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

            modal.querySelectorAll(".removeRef").forEach(btn => {
                btn.onclick = (e) => {
                    const refName = e.target.getAttribute("data-ref");
                    if (confirm(`Remove "${refName}" as reference?`)) {
                        delete referenceComponents[refName];
                        saveReferenceComponents();
                        overlay.remove();
                        updateCount();
                        showReferencesModal();
                    }
                };
            });
        }

        const closeModal = () => overlay.remove();
        modal.querySelector("#closeRefs").onclick = closeModal;
        modal.querySelector("#closeRefsBtn").onclick = closeModal;

        overlay.appendChild(modal);
        document.body.appendChild(overlay);
    }

    // ===== Backend Communication =====
    async function sendToBackend() {
        if (!selections.length) {
            showNotification("No requirements to send!", "warning");
            return;
        }

        try {
            showNotification("📤 Sending requirements to backend...", "info");

            createDefaultAppComponent();

            const parsedFeatureDetails = parseFeatureDetails(globalFeatureDetails);
            console.log("📋 Parsed feature details:", parsedFeatureDetails);

            const payload = {
                feature_request: globalFeatureRequest,
                requirements: selections.map(req => ({
                    component: req.component,
                    text: req.text,
                    requirement: req.requirement,
                    referenceComponent: req.referenceComponent,
                    isNewComponent: req.isNewComponent || false,
                    componentType: req.componentType || 'component',
                    componentDetails: req.componentDetails,
                    reference_components: req.reference_components || []
                })),
                referenceComponents: Object.keys(referenceComponents).reduce((acc, key) => {
                    const ref = referenceComponents[key];
                    acc[key] = {
                        name: ref.name,
                        text: ref.text,
                        description: ref.description || `Reference component: ${ref.name}`,
                        ...(ref.appCode && { appCode: ref.appCode }),
                        ...(ref.componentDetails && { componentDetails: ref.componentDetails })
                    };
                    return acc;
                }, {}),
                feature_details: Object.keys(parsedFeatureDetails).length > 0 ? parsedFeatureDetails : undefined
            };

            const hasAppInRequirements = payload.requirements.some(req => req.component === 'App');
            if (!hasAppInRequirements) {
                payload.requirements.push({
                    component: 'App',
                    text: 'Complete React App with routing',
                    requirement: 'Update App.js routing configuration as needed for new features',
                    referenceComponent: 'App',
                    appCode: referenceComponents['App']?.appCode,
                    isNewComponent: false
                });
            }

            if (!payload.referenceComponents['App']) {
                payload.referenceComponents['App'] = {
                    name: 'App',
                    text: 'Complete React App with routing',
                    appCode: `import React from 'react';\nimport { BrowserRouter as Router, Routes, Route } from 'react-router-dom';\n\nfunction App() {\n  return (\n    <Router>\n      <Routes>\n        <Route path="/" element={<div>Home Page</div>} />\n        <Route path="/contact" element={<div>Contact Page</div>} />\n      </Routes>\n    </Router>\n  );\n}\n\nexport default App;`,
                    description: "Main App component"
                };
            }

            if (payload.feature_details && Object.keys(payload.feature_details).length === 0) {
                delete payload.feature_details;
            }

            console.log("📤 Final payload being sent:", payload);

            const response = await fetch("http://localhost:8000/api/llm_requirements", {
                method: "POST",
                headers: {
                    "Content-Type": "application/json",
                    "X-Dev-Assistant": "v2.0"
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
                referenceComponents = {};
                globalFeatureRequest = "";
                globalFeatureDetails = "";
                saveReferenceComponents();
                updateCount();
            }

        } catch (error) {
            console.error("❌ Send failed:", error);
            showNotification("❌ Failed to send requirements", "error");
        }
    }

    // ===== Event Listeners =====
    function setupEventListeners() {
        document.addEventListener("click", (e) => {
            if (activeInputBox || e.target.closest(".dev-input-box") || e.target.closest(".dev-toolbar") || e.target.closest(".dev-modal") || e.target.closest(".dev-modal-overlay")) {
                return;
            }

            if (isNewComponentMode) {
                e.preventDefault();
                e.stopPropagation();

                const clickedElement = e.target;
                highlightElement(clickedElement);

                showNewComponentModal(clickedElement);
            } else {
                if (e.ctrlKey || e.metaKey) {
                    e.preventDefault();
                    e.stopPropagation();

                    const clickedElement = e.target;
                    const componentName = getReactComponentName(clickedElement);
                    const domPath = getEnhancedDomPath(clickedElement);

                    highlightElement(clickedElement);
                    showInputBox(e.clientX, e.clientY, clickedElement, componentName, domPath);
                }
            }
        }, true);

        document.addEventListener("keydown", (e) => {
            if (e.key === "Escape" && activeInputBox) {
                try { activeInputBox.removeEventListener("mousedown", dragStart); } catch(_) {}
                activeInputBox.remove();
                activeInputBox = null;
            }

            if (e.key === "r" && (e.ctrlKey || e.metaKey)) {
                e.preventDefault();
                showReviewModal();
            }

            if (e.key === "n" && (e.ctrlKey || e.metaKey)) {
                e.preventDefault();
                isNewComponentMode = !isNewComponentMode;
                buildToolbar();
                showNotification(
                    isNewComponentMode ? "🆕 New Component Mode: Click anywhere to add new component with context detection" : "✏️ Edit Mode: Ctrl+Click to modify existing components",
                    "info"
                );
            }
        });

        console.log("✅ Event listeners setup");
    }

    // ===== Initialize =====
    function initialize() {
        console.log("🚀 Initializing Dev Assistant...");

        globalFeatureRequest = localStorage.getItem("dev_global_feature_request") || globalFeatureRequest;
        globalFeatureDetails = localStorage.getItem("dev_global_feature_details") || globalFeatureDetails;

        const existingToolbar = document.querySelector(".dev-toolbar");
        if (existingToolbar) existingToolbar.remove();

        const existingInput = document.querySelector(".dev-input-box");
        if (existingInput) existingInput.remove();

        console.log("🔄 Always adding App component on initialization...");
        createDefaultAppComponent();

        buildToolbar();

        setupEventListeners();

        setTimeout(() => {
            showNotification("🧠 Dev Assistant Ready - Use Ctrl+Click (Edit Mode) or click anywhere (New Component Mode)", "success");
        }, 500);

        console.log("✅ Dev Assistant initialized successfully");
        console.log(`📊 ${selections.length} requirements, ${Object.keys(referenceComponents).length} references loaded`);
        console.log(`🎯 Current mode: ${isNewComponentMode ? 'New Component' : 'Edit Existing'}`);
    }

    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", initialize);
    } else {
        setTimeout(initialize, 100);
    }

})();