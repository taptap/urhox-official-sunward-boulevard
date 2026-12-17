-- Full-detail benchmark. Toggle only the conservative visibility pass.
local stage,pass,frame,prev
local plan,log={},{}
local active
local function pose()
    local p=plan[pass]
    if p[1]=="walk" then
        stage.clock(frame/30)
        stage.seek("walk",frame)
    elseif frame==0 then
        stage.clock(0)
        stage.seek("views",p[2])
    end
end
local function advance()
    pass=pass+1
    local p=plan[pass]
    if not p then
        for _,line in ipairs(log) do print(line) end
        print("EFFIC DONE "..#log)
        engine:Exit()
        return
    end
    active=p[3]
    stage.visibility.enabled=active
    frame=0
    pose()
end
local function sample()
    local stamp=Time:GetSystemTime()
    local p=plan[pass]
    if not p then return end
    local visible=stage.visibility.row~=nil
    if frame>=50 then
        log[#log+1]=string.format("EFFIC FRAME %d,%s,%d,%s,%d,%d,%d,%.4f,%d,%d,%d,%d",
            pass,p[1],p[2],active and "B" or "A",p[4],frame,stamp-prev,
            graphics:GetMainThreadFrameTime(),renderer:GetNumBatches(),renderer:GetNumPrimitives(),
            0,visible and 1 or 0) -- keep the legacy mirror column for saved CSV logs
    end
    prev=stamp
    frame=frame+1
    if frame==(p[1]=="walk" and 1019 or 200) then advance() else pose() end
end
function MeasureFrame()
    local ok,msg=pcall(sample)
    if not ok then print("EFFIC ERROR "..tostring(msg));engine:Exit() end
end
local function start()
    stage=require("LuaScripts.Stage").open()
    assert(stage.visibility,"visibility not active")
    assert(graphics.width==1920 and graphics.height==1080 and not graphics:GetVSync())
    assert(renderer:GetShadowPCFSamples()==16 and graphics:GetDeferredSupport())
    assert(#stage.scene:GetChildrenWithComponent("Camera",true)==1)
    print("EFFIC setup 1920x1080 deferred PCF16 single-view VSync=0")
    stage.scene:SetTimeScale(0)
    for i=0,6 do
        for j=1,2 do
            local b=(i+j)%2==0
            plan[#plan+1]={"views",i,b,j}
            plan[#plan+1]={"views",i,not b,j}
        end
    end
    for i,b in ipairs({false,true,true,false}) do plan[#plan+1]={"walk",-1,b,math.ceil(i/2)} end
    pass=0
    advance()
    SubscribeToEvent("EndRendering","MeasureFrame")
end
function Start()
    local ok,msg=pcall(start)
    if not ok then print("EFFIC ERROR "..tostring(msg));engine:Exit() end
end
