-- Native viewport performance at seven in-world positions, without recorder or disk readback.
local world,display
-- Alternate which preset comes first, so it has a fair share of warm and cold transitions.
local plan={{0,false}}
for n=1,6 do
    plan[#plan+1]={n,n%2==1}
    plan[#plan+1]={n,n%2==0}
end
local test=1
local function setup()
    display:set(plan[test][2])
    world.seek("views",plan[test][1])
end
local frame=0
local prev=0
local samples={}
local warm,count=50,150
local function capture()
    frame=frame+1
    if frame<warm then return end
    local now=Time:GetSystemTime()
    if frame==warm then prev=now return end
    samples[#samples+1]=now-prev
    prev=now
    if #samples<count then return end
    table.sort(samples)
    local total=0
    for _,t in ipairs(samples) do total=total+t end
    print(string.format("SUNWARD VIEW %d frames=%d ms=%d p95=%d render=%d draws=%d fast=%d",plan[test][1],count,total,
        samples[math.ceil(count*.95)],renderer:GetNumPrimitives(),renderer:GetNumBatches(),display.quick and 1 or 0))
    frame=0
    samples={}
    test=test+1
    if test>#plan then
        print("SUNWARD PROFILE PASS")
        engine:Exit()
        return
    end
    setup()
end
function ProfileFrame()
    local ok,err=pcall(capture)
    if not ok then print("SUNWARD ERROR "..tostring(err)) engine:Exit() end
end
function Start()
    assert(graphics.width==1920 and graphics.height==1080)
    world=require("LuaScripts.Stage").open()
    display=require("LuaScripts.Display").new(world)
    setup()
    SubscribeToEvent("EndRendering","ProfileFrame")
end
