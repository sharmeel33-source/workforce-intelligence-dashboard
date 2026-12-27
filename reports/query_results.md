# Query results

Produced by `python src/run_queries.py`. Queries named `real_*` use REAL OPM data; all others are SYNTHETIC.

## headcount_trend (SYNTHETIC)

```
 month_end  headcount  change_vs_previous_month  change_vs_last_year
2023-08-31       1741                       7.0                  NaN
2023-09-30       1748                       7.0                  NaN
2023-10-31       1755                       7.0                  NaN
2023-11-30       1762                       7.0                  NaN
2023-12-31       1769                       7.0                  NaN
2024-01-31       1775                       6.0                 82.0
2024-02-29       1782                       7.0                 82.0
2024-03-31       1789                       7.0                 82.0
2024-04-30       1796                       7.0                 82.0
2024-05-31       1803                       7.0                 83.0
2024-06-30       1810                       7.0                 83.0
2024-07-31       1817                       7.0                 83.0
2024-08-31       1824                       7.0                 83.0
2024-09-30       1830                       6.0                 82.0
2024-10-31       1837                       7.0                 82.0
2024-11-30       1844                       7.0                 82.0
2024-12-31       1851                       7.0                 82.0
2025-01-31       1858                       7.0                 83.0
2025-02-28       1865                       7.0                 83.0
2025-03-31       1872                       7.0                 83.0
2025-04-30       1879                       7.0                 83.0
2025-05-31       1886                       7.0                 83.0
2025-06-30       1893                       7.0                 83.0
2025-07-31       1900                       7.0                 83.0
2025-08-31       1907                       7.0                 83.0
2025-09-30       1914                       7.0                 84.0
2025-10-31       1921                       7.0                 84.0
2025-11-30       1928                       7.0                 84.0
2025-12-31       1935                       7.0                 84.0
2026-01-31       1941                       6.0                 83.0
2026-02-28       1948                       7.0                 83.0
2026-03-31       1955                       7.0                 83.0
2026-04-30       1962                       7.0                 83.0
2026-05-31       1969                       7.0                 83.0
2026-06-30       1976                       7.0                 83.0
2026-07-31       1983                       7.0                 83.0
2026-08-31       1990                       7.0                 83.0
2026-09-30       1997                       7.0                 83.0
2026-10-31       2004                       7.0                 83.0
2026-11-30       2012                       8.0                 84.0
```

## annual_attrition (SYNTHETIC)

```
year  avg_headcount  exits  voluntary_exits  attrition_pct  change_points
2023         1730.8    364              301          21.03            NaN
2024         1813.2    315              271          17.37          -3.66
2025         1896.5    316              265          16.66          -0.71
2026         1976.1    314              253          15.89          -0.77
```

## attrition_by_department (SYNTHETIC)

```
      department  avg_headcount  exits  attrition_pct  attrition_rank
Customer Support          300.5     81          26.96               1
           Sales          316.2     71          22.46               2
       Marketing          165.8     31          18.70               3
      Operations          328.1     55          16.76               4
         Finance          203.8     30          14.72               5
 Human Resources          127.0     16          12.60               6
     Engineering          531.3     55          10.35               7
```

## top_reasons_by_department (SYNTHETIC)

```
      department  position        exit_reason  exits
Customer Support         1       Compensation     71
Customer Support         2 Better opportunity     63
Customer Support         3  Work-life balance     45
     Engineering         1 Better opportunity     72
     Engineering         2       Compensation     46
     Engineering         3      Career growth     41
         Finance         1 Better opportunity     21
         Finance         2      Career growth     19
         Finance         3       Compensation     17
 Human Resources         1 Better opportunity     25
 Human Resources         2      Career growth     16
 Human Resources         3       Compensation      7
       Marketing         1      Career growth     25
       Marketing         2       Compensation     24
       Marketing         3 Better opportunity     20
      Operations         1 Better opportunity     54
      Operations         2      Career growth     50
      Operations         3       Compensation     44
           Sales         1       Compensation     58
           Sales         2 Better opportunity     54
           Sales         3      Career growth     50
```

## attrition_by_tenure (SYNTHETIC)

```
tenure_band  avg_headcount  exits  attrition_pct
  0-1 years          356.8    115          32.23
  1-3 years          528.4     87          16.46
  3-5 years          541.8     56          10.34
 5-10 years          473.6     74          15.63
  10+ years           72.1      7           9.71
```

## attrition_by_age (SYNTHETIC)

```
age_band  avg_headcount  exits  attrition_pct
   25-34          784.3    149          19.00
   35-44          691.4    110          15.91
   45-54          199.1     29          14.57
     55+           13.5      1           7.41
Under 25          280.0     48          17.14
 Unknown            4.3      2          46.15
```

## monthly_exits_running_total (SYNTHETIC)

```
year_month  exits  year_to_date
   2023-08     19           257
   2023-09     32           289
   2023-10     24           313
   2023-11     30           343
   2023-12     21           364
   2024-01     29            29
   2024-02     28            57
   2024-03     21            78
   2024-04     32           110
   2024-05     20           130
   2024-06     21           151
   2024-07     30           181
   2024-08     23           204
   2024-09     32           236
   2024-10     24           260
   2024-11     27           287
   2024-12     28           315
   2025-01     33            33
   2025-02     15            48
   2025-03     23            71
   2025-04     35           106
   2025-05     22           128
   2025-06     32           160
   2025-07     35           195
   2025-08     29           224
   2025-09     19           243
   2025-10     24           267
   2025-11     24           291
   2025-12     25           316
   2026-01     34            34
   2026-02     30            64
   2026-03     23            87
   2026-04     34           121
   2026-05     33           154
   2026-06     26           180
   2026-07     31           211
   2026-08     33           244
   2026-09     26           270
   2026-10     21           291
   2026-11     23           314
```

## recruitment_by_source (SYNTHETIC)

```
     source  applications  interviews  hires  interview_to_hire_pct  avg_days_to_hire  conversion_rank
   Referral           601         217     80                  36.87              24.2                1
     Agency           415         189     45                  23.81              43.2                2
   LinkedIn           877         479     85                  17.75              31.3                3
Career Site           600         345     53                  15.36              31.4                4
     Campus           295         172     25                  14.53              29.8                5
  Job Board          1581        1060    107                  10.09              33.3                6
```

## department_performance (SYNTHETIC)

```
      department  reviews  avg_rating  avg_target_pct  avg_training_hours            position
           Sales      296        3.30            98.5                14.6       Above company
     Engineering      505        3.26            99.2                21.8       Above company
      Operations      312        3.24            97.5                14.9       Above company
 Human Resources      122        3.20            99.2                14.1 At or below company
Customer Support      287        3.19            97.4                14.0 At or below company
         Finance      195        3.18            97.4                15.2 At or below company
       Marketing      154        3.17            96.9                14.6 At or below company
```

## rating_distribution (SYNTHETIC)

```
 rating  reviews  share_pct  avg_training_hours
      1      182        2.6                16.0
      2     1275       18.0                16.2
      3     2886       40.7                16.4
      4     2216       31.3                16.3
      5      532        7.5                17.0
```

## demographics (SYNTHETIC)

```
age_band  headcount  female  male  non_binary  not_recorded
   25-34        797     365   413          13             6
   35-44        705     305   378          10            12
   45-54        206     108    93           3             2
     55+         15       7     8           0             0
Under 25        285     131   147           2             5
 Unknown          4       1     3           0             0
```

## absence_by_department (SYNTHETIC)

```
      department  absence_pct  leave_days
Customer Support         3.61        7436
       Marketing         2.44        3988
         Finance         2.39        4920
      Operations         2.37        7720
           Sales         2.35        7580
     Engineering         2.32       12694
 Human Resources         2.22        3120
```

## first_increment_and_exit (SYNTHETIC)

```
        status  employees  avg_first_increment_pct
          Left       1040                     3.55
Still employed       1747                     3.69
```

## real_monthly (REAL)

```
 month  headcount  headcount_change  hires  deferred_resignations  other_separations
202412       8611               NaN      0                      0                  0
202501       8562             -49.0    170                      0                358
202502       8111            -451.0     36                      1                102
202503       8164              53.0     16                     17                120
202504       7990            -174.0      7                     13                191
202505       7903             -87.0     16                     39                105
202506       7758            -145.0     12                     35                 57
202507       7741             -17.0     11                     10                 39
202508       7632            -109.0     11                     55                 70
202509       7519            -113.0     19                   1180                140
202510       6243           -1276.0     42                      6                157
202511       5870            -373.0     19                      5                305
202512       5779             -91.0     18                    242                150
202601       5418            -361.0     35                      5                168
202602       5327             -91.0     12                      0                 96
202603       5243             -84.0     22                      0                 89
202604       5203             -40.0      7                      0                 47
202605       5097            -106.0     35                      0                113
202606       5086             -11.0     37                      0                 48
202607       5082              -4.0     36                      0                 58
202608       5032             -50.0     50                      1                 77
202609       4980             -52.0     42                      0                 98
202610       4890             -90.0     31                      1                110
```

## real_separation_types (REAL)

```
                          category           exit_group  separations
  TERMINATION (EXPIRED APPT/OTHER)     Other separation         1775
                              QUIT Deferred resignation         1095
                              QUIT     Other separation          425
            RETIREMENT - VOLUNTARY Deferred resignation          320
            RETIREMENT - VOLUNTARY     Other separation          202
  TERMINATION (EXPIRED APPT/OTHER) Deferred resignation          176
TRANSFER OUT - INDIVIDUAL TRANSFER     Other separation          141
            RETIREMENT - EARLY OUT     Other separation           82
                  OTHER SEPARATION     Other separation           57
            RETIREMENT - EARLY OUT Deferred resignation           15
                RETIREMENT - OTHER     Other separation           11
          REDUCTION IN FORCE (RIF)     Other separation            5
                  OTHER SEPARATION Deferred resignation            2
TRANSFER OUT - INDIVIDUAL TRANSFER Deferred resignation            2
```

## real_annual_rates (REAL)

```
 year  avg_headcount  deferred_resignations  other_separations  total_rate_pct  rate_excluding_deferred_pct
 2025         7439.3                   1603               1794           45.66                        24.12
 2026         5135.8                      7                904           17.74                        17.60
```

## real_age_service_pay (REAL)

```
age_bracket  headcount  avg_service_years  avg_basic_pay  pay_not_published
      20-24         32                1.1        90419.0                  0
      25-29        171                2.9        91097.0                  5
      30-34        314                4.2        95056.0                  5
      35-39        432                5.9        97252.0                  5
      40-44        595                8.4       102595.0                 18
      45-49        709                9.9       107807.0                 15
      50-54        693               10.7       105805.0                 20
      55-59        741               12.5       109925.0                  7
      60-64        630               12.8       107529.0                  2
 65 OR MORE        573               12.0        98274.0                  1
```

## real_groups (REAL)

```
                                         occupational_group  separations  deferred_resignations
                                BUSINESS AND INDUSTRY GROUP         2367                    986
                                    LEGAL AND KINDRED GROUP          493                    212
GENERAL ADMINISTRATIVE, CLERICAL, AND OFFICE SERVICES GROUP          487                    172
                         ENGINEERING AND ARCHITECTURE GROUP          370                     26
                                 INFORMATION AND ARTS GROUP          134                     16
                               INFORMATION TECHNOLOGY GROUP          125                     66
                           HUMAN RESOURCES MANAGEMENT GROUP          107                     30
                                           NO DATA REPORTED           98                     63
                                ACCOUNTING AND BUDGET GROUP           57                     23
                                        INVESTIGATION GROUP           52                     10
```
