-- Play.cmd supplies -demo. Editor Play defaults to free roam. F7 / F8 replay either track.
local stage,walker,display
local mode,playback,view,locked
local function cursor(active)
    locked=active
    input:SetMouseMode(active and MM_RELATIVE or MM_ABSOLUTE)
    input:SetMouseVisible(not active)
end
local function takeControl()
    if mode=="view" then walker:resume(view)
    elseif mode=="film" or mode=="walk" then walker:show() end
    mode,playback="play",nil
    stage.scene:SetTimeScale(1)
end
local function startTrack(label)
    display:set(false)
    mode=label
    playback=require("LuaScripts.Playback").new(stage,mode)
end
function Start()
    stage=require("LuaScripts.Stage").open()
    walker=require("LuaScripts.Walk").new(stage)
    display=require("LuaScripts.Display").new(stage)
    mode="play"
    for _,arg in ipairs(GetArguments()) do
        if arg=="-demo" then
            startTrack("film")
            break
        end
    end
    print("SUNWARD startup "..mode)
    cursor(true)
    SubscribeToEvent("Update","SunwardUpdate")
end
local function key(k) return input:GetKeyDown(k) and 1 or 0 end
function SunwardUpdate(_,data)
    local dt=data:GetFloat("TimeStep")
    if input:GetKeyPress(KEY_ESCAPE) then
        if mode~="play" then takeControl()
        elseif locked then cursor(false)
        else engine:Exit() end
        return
    end
    if not locked and input:GetMouseButtonPress(MOUSEB_LEFT) then cursor(true) end
    if input:GetKeyPress(KEY_R) then takeControl() walker:reset() return end
    if input:GetKeyPress(KEY_F9) and (mode=="play" or (mode=="view" and view~=0)) then
        display:set(not display.quick)
    end
    for i=0,6 do
        if input:GetKeyPress(KEY_0+i) then
            if i==0 then display:set(false) end
            mode,view,playback="view",i,nil
            stage.scene:SetTimeScale(1)
            stage.seek("views",i)
            return
        end
    end
    if input:GetKeyPress(KEY_F7) then startTrack("film") return end
    if input:GetKeyPress(KEY_F8) then startTrack("walk") return end
    local forward=key(KEY_W)-key(KEY_S)
    local strafe=key(KEY_D)-key(KEY_A)
    local dx=locked and input:GetMouseMoveX() or 0
    local dy=locked and input:GetMouseMoveY() or 0
    local crouch=input:GetKeyDown(KEY_C)
    local jump=input:GetKeyPress(KEY_SPACE)
    if mode~="play" and (forward~=0 or strafe~=0 or crouch or jump) then takeControl() end
    if mode=="play" then
        local fast=input:GetKeyDown(KEY_LSHIFT) or input:GetKeyDown(KEY_RSHIFT)
        walker:update(dt,forward,strafe,fast,crouch,jump,dx,dy)
    elseif mode=="film" or mode=="walk" then
        if input:GetKeyPress(KEY_K) then playback:toggle()
        elseif input:GetKeyPress(KEY_LEFT) then playback:step(-1)
        elseif input:GetKeyPress(KEY_RIGHT) then playback:step(1)
        elseif input:GetKeyPress(KEY_J) then playback:bookmark(-1)
        elseif input:GetKeyPress(KEY_L) then playback:bookmark(1)
        elseif not playback:update(dt) then takeControl() end
    elseif mode=="view" and (math.abs(dx)+math.abs(dy)>1) then
        takeControl()
    end
end
