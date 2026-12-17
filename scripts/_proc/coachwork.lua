-- Offline location plates and car tests. Same level, sky, sun and exposure as Play.
-- The normal game entry never runs this script or allocates these targets.
local stage, target, folder, frames, nextFrame, delay
local function advance()
    nextFrame = nextFrame+1
    local row = frames[nextFrame]
    if not row then
        print("COACHWORK FINISHED "..#frames)
        engine:Exit()
        return
    end
    stage.clock(2)
    stage.pose(row.camera,false)
    delay = row.settle
end

local function capture()
    if delay>0 then delay=delay-1 return end
    local f=frames[nextFrame]
    if not f then return end
    local img=assert(target:GetImage(),"car review readback")
    assert(img:SavePNG(folder..f.name..".png"),f.name)
    img:Dispose()
    print("COACHWORK "..f.name.." triangles "..renderer:GetNumPrimitives())
    advance()
end
function CoachworkRendered()
    local ok,msg=pcall(capture)
    if not ok then print("SUNWARD ERROR "..tostring(msg)) engine:Exit() end
end

local function setup()
    local wd=fileSystem:GetCurrentDir():gsub("\\","/")..".cache/sunward-cars/"
    local f=File(wd.."views.txt",FILE_READ)
    assert(f:IsOpen(),"missing views file")
    local label,mode,w,h=f:ReadLine():match("^([%w_%-]+) (%a+) (%d+) (%d+)$")
    assert(label and (mode=="probe" or mode=="street"))
    w,h=tonumber(w),tonumber(h)
    folder=wd..label.."/"
    frames={}
    while not f.eof do
        local line=f:ReadLine()
        local values={}
        for field in line:gmatch("%S+") do values[#values+1]=field end
        if #values>0 then
            assert(#values==8 and values[1]:match("^[%w_%-]+$"),line)
            local pose={}
            for i=3,8 do pose[#pose+1]=assert(tonumber(values[i])) end
            frames[#frames+1]={name=values[1],settle=tonumber(values[2]),camera=pose}
        end
    end
    f:Close()
    assert(#frames>0)
    stage=require("LuaScripts.Stage").open()
    if mode=="probe" then
        -- Hide all parked cars, including glazing, so a probe never reflects itself.
        local hidden=0
        for _,node in ipairs(stage.scene:GetChildrenWithComponent("StaticModel",true)) do
            local number=tonumber(node.name:match("  (%d+)$"))
            if number and number>=1451 and number<=1464 then
                node:GetComponent("StaticModel"):SetEnabled(false)
                hidden=hidden+1
            elseif node.name:match("^Tyre contact  %d+$") then
                node:GetComponent("StaticModel"):SetEnabled(false)
            end
        end
        assert(hidden==14,"check parked vehicle indices")
        stage.reflection.quick=true
    end
    renderer:SetNumViewports(0)
    target=Texture2D()
    target:SetNumLevels(1)
    target:SetSRGB(true)
    assert(target:SetSize(w,h,Graphics:GetRGBAFormat(),TEXTURE_RENDERTARGET))
    local surface=target:GetRenderSurface()
    surface:SetViewport(0,stage.viewport)
    surface:SetUpdateMode(SURFACE_UPDATEALWAYS)
    stage.camera.autoAspectRatio=false
    stage.camera.aspectRatio=w/h
    stage.scene:SetTimeScale(0)
    nextFrame=0
    advance()
    SubscribeToEvent("EndRendering","CoachworkRendered")
end
function Start()
    local ok,msg=pcall(setup)
    if not ok then print("SUNWARD ERROR "..tostring(msg)) engine:Exit() end
end
