-- The TPC-C consistency conditions 1 to 4 (TPC-C 5.11, clause 3.3.2), each
-- as the number of warehouses or districts that break it; all must be 0.
SELECT 'condition 1 (W_YTD = sum of D_YTD)', COUNT(*) FROM (SELECT W_ID, W_YTD, (SELECT SUM(D_YTD) FROM DISTRICT WHERE D_W_ID = W_ID) AS S FROM WAREHOUSE) AS T WHERE W_YTD <> S;
SELECT 'condition 2 (D_NEXT_O_ID - 1 = max O_ID = max NO_O_ID)', COUNT(*) FROM DISTRICT D WHERE D.D_NEXT_O_ID - 1 <> (SELECT MAX(O_ID) FROM ORDERS WHERE O_W_ID = D.D_W_ID AND O_D_ID = D.D_ID) OR D.D_NEXT_O_ID - 1 <> (SELECT MAX(NO_O_ID) FROM NEW_ORDER WHERE NO_W_ID = D.D_W_ID AND NO_D_ID = D.D_ID);
SELECT 'condition 3 (max NO_O_ID - min NO_O_ID + 1 = new orders)', COUNT(*) FROM (SELECT NO_W_ID, NO_D_ID, MAX(NO_O_ID) - MIN(NO_O_ID) + 1 AS SPAN, COUNT(*) AS N FROM NEW_ORDER GROUP BY NO_W_ID, NO_D_ID) AS T WHERE SPAN <> N;
SELECT 'condition 4 (sum of O_OL_CNT = order lines)', COUNT(*) FROM (SELECT O_W_ID, O_D_ID, SUM(O_OL_CNT) AS S FROM ORDERS GROUP BY O_W_ID, O_D_ID) AS A JOIN (SELECT OL_W_ID, OL_D_ID, COUNT(*) AS N FROM ORDER_LINE GROUP BY OL_W_ID, OL_D_ID) AS B ON A.O_W_ID = B.OL_W_ID AND A.O_D_ID = B.OL_D_ID WHERE A.S <> B.N;
