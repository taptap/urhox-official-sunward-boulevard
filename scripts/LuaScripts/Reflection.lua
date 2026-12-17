-- The project has three +Z-facing glazed shopfronts. One mirrored view serves
-- the closest visible frontage. All offsets are from the authored facade pivot.
local M = {}
local panes = {
    Breakwater_Crystal={left=-10.614,right=10.614,face=-.255},
    Jollies_Crystal={left=-10.528,right=10.129,face=-.263},
    Blanco_Crystal={left=-6.689,right=6.689,face=-.233}
}
local normal = Vector3(0,0,1)

local function findPane(r)
    if r.quick then return nil,0 end
    local p = r.stage.node.worldPosition
    local best, distance = nil, 26
    for _,f in ipairs(r.frontages) do
        local dz = p.z-f.plane
        if dz>.03 and dz<distance then
            local dx = math.max(0,f.left-p.x,p.x-f.right)
            local range = math.sqrt(dx*dx+dz*dz)
            if range<distance and r.stage.camera.frustum:IsInsideFast(f.box)~=OUTSIDE then
                best,distance = f,range
            end
        end
    end
    return best, math.min(1,(26-distance)/10)
end

local function update(r)
    local f, weight = findPane(r)
    if r.weight~=weight then
        r.material:SetShaderParameter("mirror_strength",weight)
        r.weight=weight
    end
    if not f then return end
    local cam, source = r.camera, r.stage.camera
    if f~=r.previous then
        cam.reflectionPlane=Plane(normal,Vector3(0,0,f.plane))
        r.previous=f
    end
    -- Includes the recording lens's subpixel jitter and off-centre projection.
    cam.aspectRatio=source.aspectRatio
    cam.fov=source.fov
    cam.projectionOffset=source.projectionOffset
    r.surface:QueueUpdate()
    r.count=r.count+1
    if r.count==1 then print("SUNWARD mirror plane "..f.plane.." aspect "..cam.aspectRatio) end
end

function M.attach(stage)
    local material=assert(cache:GetResource("Material","Materials/Sunward/plateGlass.xml"))
    local frontages={}
    local nodes=stage.scene:GetChildrenWithComponent("StaticModel",true)
    for _,node in ipairs(nodes) do
        local spec=panes[node.name:match("^(.-)  %d+$")]
        if spec then
            local p=node.worldPosition
            local z=p.z+spec.face
            local left, right=p.x+spec.left, p.x+spec.right
            local box=BoundingBox(Vector3(left,p.y+.08,z-.03),Vector3(right,p.y+3.96,z+.03))
            frontages[#frontages+1]={pivot=p,plane=z,left=left,right=right,box=box}
        end
    end
    -- The reflected eye is behind the facade. Exclude the building and its
    -- coincident cabinet groups so the return sees the street through the wall.
    -- These view masks have no effect on physics or the main camera.
    for _,node in ipairs(nodes) do
        local p=node.worldPosition
        for _,f in ipairs(frontages) do
            if math.abs(p.x-f.pivot.x)<.01 and math.abs(p.z-f.pivot.z)<.01 then
                node:GetComponent("StaticModel").viewMask=4
                break
            end
        end
    end
    local camera=stage.node:CreateChild("Storefront reflection"):CreateComponent("Camera")
    camera.farClip=96
    camera.nearClip=.045
    camera.autoAspectRatio=false
    camera.useReflection=true
    camera.viewMask=3
    local texture=Texture2D()
    texture:SetNumLevels(1)
    texture:SetSRGB(true)
    assert(texture:SetSize(768,432,Graphics:GetRGBAFormat(),TEXTURE_RENDERTARGET),"window reflection buffer")
    texture.filterMode=FILTER_BILINEAR
    local surface=texture:GetRenderSurface()
    local view=Viewport(stage.scene,camera)
    surface:SetViewport(0,view)
    surface:SetUpdateMode(SURFACE_MANUALUPDATE)
    assert(material:SetSurfaceTexture("street_image",texture),"window reflection input")
    local r={stage=stage,material=material,frontages=frontages,texture=texture,
             surface=surface,camera=camera,view=view,count=0,quick=false}
    stage.reflection=r
    _G.SunwardMirror=function() update(r) end
    SubscribeToEvent("PostUpdate","SunwardMirror")
end

return M
