SELECT count(*) AS timeouts
FROM events
WHERE service = 'desk-agent' AND env = :environment
  AND event = 'ticket_tool_finished' AND outcome = 'timeout'
  AND time > :window_end - 300 AND time <= :window_end;
