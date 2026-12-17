-- One world and one physical camera shared by Play, editorial replay and offline recording.
local S={}
S.timeline=require("LuaScripts.Lenses")
local function load(scene)
    local file=assert(cache:GetResource("XMLFile","Scenes/Sunward.xml"),"Sunward.xml")
    -- Desktop file mounts may not include an Asset Registry. Resolve the editor's real
    -- UUIDs inside the same scene before deserialization only in that case.
    local paths=require("LuaScripts.LocalBindings")
    local token=next(paths)
    if not cache:Exists(token) then
        local xml=XMLFile()
        local content,hits=file:ToString():gsub("uuid://[%w_%-]+",paths)
        print("SUNWARD local references "..hits)
        assert(xml:FromString(content),"asset references")
        file=xml
    end
    assert(scene:LoadXML(file:GetRoot()),"Sunward LoadXML")
end

function S.open()
    renderer:SetDrawShadows(true)
    renderer:SetShadowQuality(SHADOWQUALITY_PCF_24BIT)
    renderer:SetShadowMapSize(4096)
    renderer:SetShadowPCFSamples(16)
    renderer:SetShadowSoftness(2.6)
    renderer:SetDynamicInstancing(true)
    renderer:SetTextureAnisotropy(8)
    renderer:SetTextureFilterMode(FILTER_ANISOTROPIC)
    renderer:SetVolumetricFogFroxelEnabled(true)
    renderer:SetVolumetricFogQuality(VOLUMETRIC_FOG_QUALITY_ULTRA)
    local scene=Scene()
    load(scene)
    S.scene=scene
    S.octree=assert(scene:GetComponent("Octree"))
    S.node=assert(scene:GetChild("Sunward Camera"))
    S.camera=assert(S.node:GetComponent("Camera"))
    S.dof=assert(S.node:GetComponent("DepthOfField"))
    S.zone=assert(scene:GetComponent("Zone",true))
    S.capture=assert(scene:GetComponent("SkyLightCapture",true))
    S.sun=assert(scene:GetChild("Sun | 36.5 degrees",true):GetComponent("Light"))
    S.cloud=assert(scene:GetComponent("VolumetricCloud",true))
    S.camera.autoAspectRatio=true
    S.overhead=false
    print("SUNWARD exposure "..S.zone.autoExposureMaxBrightness.." sun "..tostring(S.sun.node.direction))
    local view=Viewport(scene,S.camera)
    renderer:SetViewport(0,view)
    S.viewport=view
    local models=scene:GetChildrenWithComponent("StaticModel",true)
    S.visibility=require("LuaScripts.Visibility").new(S,models)
    if S.visibility then
        _G.SunwardVisibility=function() S.visibility:update() end
        SubscribeToEvent("PostUpdate","SunwardVisibility")
    end
    print("SUNWARD grade "..tostring(S.zone.tonemapMode).." "..(S.zone.tonemapLUT and S.zone.tonemapLUT.name or "no LUT"))
    print("SUNWARD loaded: "..graphics.width.."x"..graphics.height.." deferred="..tostring(graphics:GetDeferredSupport()).." models="..#models)
    return S
end

-- Extend the directional cascades just for the 213 m aerial survey.
function S.aerial(high)
    if S.overhead==high then return end
    S.overhead=high
    if high then S.sun.shadowCascade=CascadeParameters(195,271,363,620,0.92)
    else S.sun.shadowCascade=CascadeParameters(10.2,33,83,232,0.89) end
end

function S.clock(t)
    S.scene:SetElapsedTime(t)
    S.cloud.weatherTime=t
end

function S.pose(row,film)
    S.aerial(row[2]>100)
    S.node.position=Vector3(row[1],row[2],row[3])
    S.node.rotation=Quaternion(row[4],row[5],0)
    S.camera.fov=row[6]
    local dof=S.dof
    if not film then
        dof.enabled=false
        return
    end
    local cut=S.timeline.cuts[row[8]]
    local f=row[7]
    local lens=cut.lens*0.001
    local circle=0.000027
    local depth=math.max(0.018,2*f*math.max(f-lens,0.01)*cut.fstop*circle/(lens*lens))
    local b=graphics.width/0.036*(lens*lens)/(math.max(f-lens,0.01)*cut.fstop)
    dof.enabled=b>1.25
    dof.focalDistance=f
    dof.focalRange=depth
    dof.maxBlur=math.min(5.75,0.195*b)
    dof.nearBlurScale=0.47
    dof.farBlurScale=0.73
    dof.bokehBrightness=0.16
end

-- Continuous samples stay inside one editorial shot, even at a cut.
function S.key(track,index,subframe)
    local keys=S.timeline[track]
    local a=assert(keys[index+1],"missing key "..index)
    if not subframe or subframe==0 then return a end
    local b=keys[index+1+(subframe<0 and -1 or 1)]
    if not b or a[8]~=b[8] then return a end
    local f=math.abs(subframe)
    local row={}
    for i=1,(track=="film" and 7 or 6) do
        local diff=b[i]-a[i]
        if i==5 then diff=(diff+180)%360-180 end
        row[i]=a[i]+diff*f
    end
    row[8]=a[8]
    return row
end

function S.seek(track,index,subframe)
    local row=S.key(track,index,subframe)
    S.pose(row,track=="film")
end
return S
