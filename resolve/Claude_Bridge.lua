-- Claude_Bridge: start once from Workspace > Scripts. Stays alive and runs every job
-- dropped into ~/claude-grade/bridge/in/job.lua, so no further clicks are needed.
-- Job signature: local r, log, BASE, S = ...   (S persists between jobs)
local BASE = os.getenv("HOME") .. "/claude-grade/"   -- the folder that holds rz and fastgrade.py
local B = BASE .. "bridge/"
local r = resolve or Resolve()
local S = {}
local function wait(s) if bmd and bmd.wait then bmd.wait(s) else local t = os.clock() + s; while os.clock() < t do end end end
local function write(path, text) local f = io.open(path .. ".tmp", "w"); if not f then return end; f:write(text); f:close(); os.rename(path .. ".tmp", path) end
local token = tostring(os.time()) .. "-" .. tostring(math.random(1e6))
write(B .. "owner", token)
local tick = 0
while true do
  local o = io.open(B .. "owner"); local cur = o and o:read("*a") or ""; if o then o:close() end
  if cur ~= token then break end -- a newer bridge took over
  local f = io.open(B .. "in/job.lua")
  if f then
    local src = f:read("*a"); f:close(); os.remove(B .. "in/job.lua")
    local id = src:match("^%-%- id:(%S+)") or "noid"
    local out = {}
    local function log(s) out[#out + 1] = tostring(s) end
    local t0 = os.clock()
    if src:find("BRIDGE_STOP", 1, true) then write(B .. "out/" .. id .. ".txt", "stopped\n"); os.remove(B .. "alive"); break end
    local ok, err = pcall(function()
      local chunk, lerr = loadstring(src, "job")
      if not chunk then error("load: " .. tostring(lerr)) end
      local ret = chunk(r, log, BASE, S)
      if ret ~= nil then log("return: " .. tostring(ret)) end
    end)
    if not ok then log("error: " .. tostring(err)) end
    write(B .. "out/" .. id .. ".txt", table.concat(out, "\n") .. "\n")
  else
    wait(0.05)
  end
  tick = tick + 1
  if tick % 20 == 0 then write(B .. "alive", tostring(os.time())) end
end
