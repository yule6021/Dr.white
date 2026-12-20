-- 演示数据脚本：约 246 个商品、15 个分类、一年期进销存流水，需先执行 build.sql

USE SupermarketDB;
GO
SET NOCOUNT ON;
SET XACT_ABORT ON;

DECLARE @Today DATE = CAST(GETDATE() AS DATE);
DECLARE @StartDate DATE = DATEADD(DAY, -364, @Today);   -- 近一年窗口：包含今天共 365 天

-- ---------- 1. 商品目录：15 个分类 / 246 个 SKU ----------
CREATE TABLE #SeedProducts (
    ProductID INT PRIMARY KEY,
    ProductName NVARCHAR(50) NOT NULL,
    Pinyin NVARCHAR(60) NULL,
    PinyinInitials NVARCHAR(20) NULL,
    Category NVARCHAR(30) NOT NULL,
    PurchasePrice DECIMAL(10,2) NOT NULL,
    SalePrice DECIMAL(10,2) NOT NULL,
    Unit NVARCHAR(10) NOT NULL
);

INSERT INTO #SeedProducts (ProductID, ProductName, Pinyin, PinyinInitials, Category, PurchasePrice, SalePrice, Unit) VALUES
(1, N'可口可乐500ml', N'kekoukele500ml', N'kkkl500ml', N'饮料', 2.50, 3.50, N'瓶'),
(2, N'农夫山泉550ml', N'nongfushanquan550ml', N'nfsq550ml', N'饮料', 1.20, 2.00, N'瓶'),
(3, N'百事可乐500ml', N'baishikele500ml', N'bskl500ml', N'饮料', 2.40, 3.50, N'瓶'),
(4, N'雪碧500ml', N'xuebi500ml', N'xb500ml', N'饮料', 2.50, 3.50, N'瓶'),
(5, N'怡宝纯净水555ml', N'yibaochunjingshui555ml', N'ybcjs555ml', N'饮料', 1.20, 2.00, N'瓶'),
(6, N'康师傅冰红茶500ml', N'kangshifubinghongcha500ml', N'ksfbhc500ml', N'饮料', 2.20, 3.50, N'瓶'),
(7, N'统一绿茶500ml', N'tongyilvcha500ml', N'tylc500ml', N'饮料', 2.20, 3.50, N'瓶'),
(8, N'脉动青柠味600ml', N'maidongqingningwei600ml', N'mdqnw600ml', N'饮料', 3.50, 5.00, N'瓶'),
(9, N'元气森林气泡水480ml', N'yuanqisenlinqipaoshui480ml', N'yqslqps480ml', N'饮料', 4.00, 5.50, N'瓶'),
(10, N'百岁山570ml', N'baisuishan570ml', N'bss570ml', N'饮料', 2.60, 4.00, N'瓶'),
(11, N'王老吉310ml', N'wanglaoji310ml', N'wlj310ml', N'饮料', 2.60, 4.00, N'罐'),
(12, N'加多宝310ml', N'jiaduobao310ml', N'jdb310ml', N'饮料', 2.60, 4.00, N'罐'),
(13, N'红牛250ml', N'hongniu250ml', N'hn250ml', N'饮料', 4.50, 6.50, N'罐'),
(14, N'美汁源果粒橙420ml', N'meizhiyuanguolicheng420ml', N'mzyglc420ml', N'饮料', 3.00, 4.50, N'瓶'),
(15, N'东方树叶乌龙茶500ml', N'dongfangshuyewulongcha500ml', N'dfsywlc500ml', N'饮料', 3.80, 5.50, N'瓶'),
(16, N'三得利乌龙茶500ml', N'sandeliwulongcha500ml', N'sdlwlc500ml', N'饮料', 3.80, 5.50, N'瓶'),
(17, N'水溶C100 445ml', N'shuirongC100 445ml', N'srC100 445ml', N'饮料', 3.80, 5.50, N'瓶'),
(18, N'芬达橙味500ml', N'fendachengwei500ml', N'fdcw500ml', N'饮料', 2.40, 3.50, N'瓶'),
(19, N'娃哈哈AD钙奶220ml', N'wahahaADgainai220ml', N'whhADgn220ml', N'饮料', 1.50, 2.50, N'瓶'),
(20, N'旺仔牛奶245ml', N'wangzainiunai245ml', N'wznn245ml', N'饮料', 3.80, 5.50, N'罐'),
(21, N'维他柠檬茶250ml', N'weitaningmengcha250ml', N'wtnmc250ml', N'饮料', 3.20, 4.50, N'盒'),
(22, N'屈臣氏苏打水330ml', N'quchenshisudashui330ml', N'qcssds330ml', N'饮料', 3.50, 5.00, N'罐'),
(23, N'尖叫运动饮料550ml', N'jianjiaoyundongyinliao550ml', N'jjydyl550ml', N'饮料', 3.30, 4.80, N'瓶'),
(24, N'康师傅茉莉蜜茶500ml', N'kangshifumolimicha500ml', N'ksfmlmc500ml', N'饮料', 2.20, 3.50, N'瓶'),
(25, N'伊利纯牛奶250ml', N'yilichunniunai250ml', N'ylcnn250ml', N'乳品', 2.10, 3.20, N'盒'),
(26, N'蒙牛纯牛奶250ml', N'mengniuchunniunai250ml', N'mncnn250ml', N'乳品', 2.10, 3.20, N'盒'),
(27, N'特仑苏纯牛奶250ml', N'telunsuchunniunai250ml', N'tlscnn250ml', N'乳品', 3.60, 5.50, N'盒'),
(28, N'金典纯牛奶250ml', N'jindianchunniunai250ml', N'jdcnn250ml', N'乳品', 3.80, 5.80, N'盒'),
(29, N'光明鲜牛奶950ml', N'guangmingxianniunai950ml', N'gmxnn950ml', N'乳品', 8.50, 12.80, N'瓶'),
(30, N'伊利安慕希酸奶205g', N'yilianmuxisuannai205g', N'ylamxsn205g', N'乳品', 4.50, 6.50, N'盒'),
(31, N'蒙牛纯甄酸奶200g', N'mengniuchunzhensuannai200g', N'mnczsn200g', N'乳品', 3.80, 5.50, N'盒'),
(32, N'君乐宝酸奶100g', N'junlebaosuannai100g', N'jlbsn100g', N'乳品', 1.60, 2.50, N'杯'),
(33, N'养乐多活菌型乳酸菌100ml', N'yangleduohuojunxingrusuanjun100ml', N'yldhjxrsj100ml', N'乳品', 2.20, 3.50, N'瓶'),
(34, N'味全活性乳酸菌435ml', N'weiquanhuoxingrusuanjun435ml', N'wqhxrsj435ml', N'乳品', 5.50, 8.00, N'瓶'),
(35, N'光明酸奶风味发酵乳180g', N'guangmingsuannaifengweifajiaoru180g', N'gmsnfwfjr180g', N'乳品', 3.50, 5.20, N'杯'),
(36, N'简爱裸酸奶135g', N'jianailuosuannai135g', N'jalsn135g', N'乳品', 3.80, 5.80, N'杯'),
(37, N'三元早餐奶250ml', N'sanyuanzaocannai250ml', N'syzcn250ml', N'乳品', 2.30, 3.50, N'盒'),
(38, N'妙可蓝多奶酪棒500g', N'miaokelanduonailaobang500g', N'mkldnlb500g', N'乳品', 26.00, 36.00, N'袋'),
(39, N'安佳黄油227g', N'anjiahuangyou227g', N'ajhy227g', N'乳品', 29.00, 39.90, N'块'),
(40, N'伊利舒化无乳糖牛奶220ml', N'yilishuhuawurutangniunai220ml', N'ylshwrtnn220ml', N'乳品', 3.90, 5.80, N'盒'),
(41, N'乐事薯片原味70g', N'leshishupianyuanwei70g', N'lsspyw70g', N'零食', 4.20, 6.50, N'袋'),
(42, N'奥利奥夹心饼干116g', N'aoliaojiaxinbinggan116g', N'alajxbg116g', N'零食', 5.80, 8.50, N'盒'),
(43, N'旺旺雪饼84g', N'wangwangxuebing84g', N'wwxb84g', N'零食', 4.50, 6.50, N'袋'),
(44, N'卫龙辣条大面筋106g', N'weilonglatiaodamianjin106g', N'wlltdmj106g', N'零食', 3.50, 5.50, N'袋'),
(45, N'乐事薯片黄瓜味70g', N'leshishupianhuangguawei70g', N'lssphgw70g', N'零食', 4.20, 6.50, N'袋'),
(46, N'好丽友派6枚', N'haoliyoupai6mei', N'hlyp6m', N'零食', 9.50, 13.50, N'盒'),
(47, N'达利园蛋黄派500g', N'daliyuandanhuangpai500g', N'dlydhp500g', N'零食', 10.50, 15.50, N'袋'),
(48, N'三只松鼠每日坚果', N'sanzhisongshumeirijianguo', N'szssmrjg', N'零食', 18.00, 26.90, N'盒'),
(49, N'徐福记沙琪玛', N'xufujishaqima', N'xfjsqm', N'零食', 8.50, 12.50, N'袋'),
(50, N'洽洽香瓜子150g', N'qiaqiaxiangguazi150g', N'qqxgz150g', N'零食', 5.50, 8.00, N'袋'),
(51, N'旺旺仙贝84g', N'wangwangxianbei84g', N'wwxb84g', N'零食', 4.50, 6.50, N'袋'),
(52, N'德芙丝滑巧克力43g', N'defusihuaqiaokeli43g', N'dfshqkl43g', N'零食', 5.50, 8.00, N'块'),
(53, N'士力架花生夹心51g', N'shilijiahuashengjiaxin51g', N'sljhsjx51g', N'零食', 3.80, 5.50, N'块'),
(54, N'品客薯片原味110g', N'pinkeshupianyuanwei110g', N'pkspyw110g', N'零食', 8.50, 12.50, N'罐'),
(55, N'可比克薯片烧烤味60g', N'kebikeshupianshaokaowei60g', N'kbkspskw60g', N'零食', 3.50, 5.00, N'袋'),
(56, N'上好佳鲜虾片40g', N'shanghaojiaxianxiapian40g', N'shjxxp40g', N'零食', 2.50, 4.00, N'袋'),
(57, N'趣多多曲奇饼干85g', N'quduoduoquqibinggan85g', N'qddqqbg85g', N'零食', 4.20, 6.50, N'袋'),
(58, N'良品铺子猪肉脯100g', N'liangpinpuzizhuroupu100g', N'lppzzrp100g', N'零食', 12.00, 18.00, N'袋'),
(59, N'开心果100g', N'kaixinguo100g', N'kxg100g', N'零食', 13.00, 19.80, N'袋'),
(60, N'阿尔卑斯棒棒糖', N'aerbeisibangbangtang', N'aebsbbt', N'零食', 0.50, 1.00, N'支'),
(61, N'不二家牛奶糖', N'buerjianiunaitang', N'bejnnt', N'零食', 6.50, 9.50, N'袋'),
(62, N'亿滋闲趣饼干', N'yizixianqubinggan', N'yzxqbg', N'零食', 4.80, 7.00, N'袋'),
(63, N'好吃点香脆核桃饼', N'haochidianxiangcuihetaobing', N'hcdxchtb', N'零食', 4.50, 6.50, N'袋'),
(64, N'盼盼法式小面包', N'panpanfashixiaomianbao', N'ppfsxmb', N'零食', 6.50, 9.50, N'袋'),
(65, N'嘉顿威化饼干', N'jiadunweihuabinggan', N'jdwhbg', N'零食', 6.00, 9.00, N'袋'),
(66, N'溜溜梅青梅', N'liuliumeiqingmei', N'llmqm', N'零食', 5.50, 8.50, N'袋'),
(67, N'康师傅红烧牛肉面', N'kangshifuhongshaoniuroumian', N'ksfhsnrm', N'方便食品', 3.00, 4.50, N'桶'),
(68, N'双汇火腿肠', N'shuanghuihuotuichang', N'shhtc', N'方便食品', 1.50, 2.50, N'根'),
(69, N'统一老坛酸菜面', N'tongyilaotansuancaimian', N'tyltscm', N'方便食品', 3.00, 4.50, N'桶'),
(70, N'康师傅香辣牛肉面', N'kangshifuxianglaniuroumian', N'ksfxlnrm', N'方便食品', 3.00, 4.50, N'桶'),
(71, N'金锣王中王火腿肠', N'jinluowangzhongwanghuotuichang', N'jlwzwhtc', N'方便食品', 1.60, 2.50, N'根'),
(72, N'白象大骨面', N'baixiangdagumian', N'bxdgm', N'方便食品', 2.80, 4.50, N'桶'),
(73, N'汤达人日式豚骨面', N'tangdarenrishitungumian', N'tdrrstgm', N'方便食品', 5.00, 7.50, N'桶'),
(74, N'乌江涪陵榨菜', N'wujiangfulingzhacai', N'wjflzc', N'方便食品', 2.00, 3.00, N'袋'),
(75, N'老干妈风味豆豉210g', N'laoganmafengweidouchi210g', N'lgmfwdc210g', N'方便食品', 7.50, 10.50, N'瓶'),
(76, N'合味道海鲜面', N'heweidaohaixianmian', N'hwdhxm', N'方便食品', 4.80, 7.00, N'桶'),
(77, N'火鸡面', N'huojimian', N'hjm', N'方便食品', 4.50, 7.00, N'袋'),
(78, N'螺蛳粉', N'luosifen', N'lsf', N'方便食品', 6.50, 10.00, N'袋'),
(79, N'自热米饭', N'ziremifan', N'zrmf', N'方便食品', 12.00, 18.00, N'盒'),
(80, N'自热火锅', N'zirehuoguo', N'zrhg', N'方便食品', 20.00, 29.90, N'盒'),
(81, N'梅林午餐肉', N'meilinwucanrou', N'mlwcr', N'方便食品', 10.50, 15.50, N'盒'),
(82, N'海天拌饭酱300g', N'haitianbanfanjiang300g', N'htbfj300g', N'方便食品', 9.50, 13.50, N'瓶'),
(83, N'金龙鱼大豆油5L', N'jinlongyudadouyou5L', N'jlyddy5L', N'粮油调味', 45.00, 59.90, N'桶'),
(84, N'五常大米5kg', N'wuchangdami5kg', N'wcdm5kg', N'粮油调味', 32.00, 45.90, N'袋'),
(85, N'福临门调和油5L', N'fulinmentiaoheyou5L', N'flmthy5L', N'粮油调味', 42.00, 56.90, N'桶'),
(86, N'鲁花花生油5L', N'luhuahuashengyou5L', N'lhhsy5L', N'粮油调味', 79.00, 109.00, N'桶'),
(87, N'金龙鱼东北大米5kg', N'jinlongyudongbeidami5kg', N'jlydbdm5kg', N'粮油调味', 28.00, 39.90, N'袋'),
(88, N'福临门面粉2.5kg', N'fulinmenmianfen2.5kg', N'flmmf2.5kg', N'粮油调味', 9.50, 13.50, N'袋'),
(89, N'海天酱油500ml', N'haitianjiangyou500ml', N'htjy500ml', N'粮油调味', 6.50, 9.50, N'瓶'),
(90, N'陈克明挂面1kg', N'chenkemingguamian1kg', N'ckmgm1kg', N'粮油调味', 6.00, 8.90, N'袋'),
(91, N'李锦记生抽500ml', N'lijinjishengchou500ml', N'ljjsc500ml', N'粮油调味', 7.50, 10.90, N'瓶'),
(92, N'恒顺香醋500ml', N'hengshunxiangcu500ml', N'hsxc500ml', N'粮油调味', 5.00, 7.50, N'瓶'),
(93, N'太太乐鸡精200g', N'taitailejijing200g', N'ttljj200g', N'粮油调味', 7.50, 10.50, N'袋'),
(94, N'中盐食用盐400g', N'zhongyanshiyongyan400g', N'zysyy400g', N'粮油调味', 1.50, 2.50, N'袋'),
(95, N'白砂糖400g', N'baishatang400g', N'bst400g', N'粮油调味', 3.50, 5.00, N'袋'),
(96, N'王守义十三香45g', N'wangshouyishisanxiang45g', N'wsyssx45g', N'粮油调味', 3.00, 4.50, N'盒'),
(97, N'老干妈油辣椒210g', N'laoganmayoulajiao210g', N'lgmylj210g', N'粮油调味', 8.00, 11.50, N'瓶'),
(98, N'六月香豆瓣酱300g', N'liuyuexiangdoubanjiang300g', N'lyxdbj300g', N'粮油调味', 5.50, 8.00, N'盒'),
(99, N'龙口粉丝200g', N'longkoufensi200g', N'lkfs200g', N'粮油调味', 4.50, 6.50, N'袋'),
(100, N'紫菜40g', N'zicai40g', N'zc40g', N'粮油调味', 4.00, 6.00, N'袋'),
(101, N'红富士苹果', N'hongfushipingguo', N'hfspg', N'生鲜果蔬', 4.50, 7.99, N'斤'),
(102, N'香蕉', N'xiangjiao', N'xj', N'生鲜果蔬', 2.80, 4.50, N'斤'),
(103, N'西红柿', N'xihongshi', N'xhs', N'生鲜果蔬', 2.50, 4.00, N'斤'),
(104, N'黄瓜', N'huanggua', N'hg', N'生鲜果蔬', 2.00, 3.50, N'斤'),
(105, N'土豆', N'tudou', N'td', N'生鲜果蔬', 1.50, 2.50, N'斤'),
(106, N'大白菜', N'dabaicai', N'dbc', N'生鲜果蔬', 1.00, 1.80, N'斤'),
(107, N'砂糖橘', N'shatangju', N'stj', N'生鲜果蔬', 3.50, 5.99, N'斤'),
(108, N'上海青', N'shanghaiqing', N'shq', N'生鲜果蔬', 2.00, 3.50, N'斤'),
(109, N'菠菜', N'bocai', N'bc', N'生鲜果蔬', 2.50, 4.50, N'斤'),
(110, N'生菜', N'shengcai', N'sc', N'生鲜果蔬', 2.20, 3.80, N'斤'),
(111, N'赣南脐橙', N'gannanqicheng', N'gnqc', N'生鲜果蔬', 3.80, 6.50, N'斤'),
(112, N'皇冠梨', N'huangguanli', N'hgl', N'生鲜果蔬', 3.20, 5.50, N'斤'),
(113, N'西瓜', N'xigua', N'xg', N'生鲜果蔬', 1.80, 2.99, N'斤'),
(114, N'胡萝卜', N'huluobo', N'hlb', N'生鲜果蔬', 1.80, 3.00, N'斤'),
(115, N'青椒', N'qingjiao', N'qj', N'生鲜果蔬', 2.50, 4.50, N'斤'),
(116, N'洋葱', N'yangcong', N'yc', N'生鲜果蔬', 1.50, 2.50, N'斤'),
(117, N'生姜', N'shengjiang', N'sj', N'生鲜果蔬', 4.50, 7.50, N'斤'),
(118, N'西兰花', N'xilanhua', N'xlh', N'生鲜果蔬', 3.50, 5.99, N'斤'),
(119, N'火龙果', N'huolongguo', N'hlg', N'生鲜果蔬', 4.50, 7.50, N'个'),
(120, N'猕猴桃', N'mihoutao', N'mht', N'生鲜果蔬', 3.50, 5.50, N'个'),
(121, N'冬枣', N'dongzao', N'dz', N'生鲜果蔬', 6.50, 10.80, N'斤'),
(122, N'阳光玫瑰葡萄', N'yangguangmeiguiputao', N'ygmgpt', N'生鲜果蔬', 12.00, 19.80, N'斤'),
(123, N'猪五花肉', N'zhuwuhuarou', N'zwhr', N'肉禽蛋', 13.00, 19.80, N'斤'),
(124, N'鲜鸡蛋30枚', N'xianjidan30mei', N'xjd30m', N'肉禽蛋', 22.00, 29.90, N'盒'),
(125, N'猪里脊肉', N'zhulijirou', N'zljr', N'肉禽蛋', 15.00, 22.80, N'斤'),
(126, N'鸡胸肉', N'jixiongrou', N'jxr', N'肉禽蛋', 8.50, 12.80, N'斤'),
(127, N'猪排骨', N'zhupaigu', N'zpg', N'肉禽蛋', 18.00, 26.80, N'斤'),
(128, N'牛腩', N'niunan', N'nn', N'肉禽蛋', 32.00, 45.80, N'斤'),
(129, N'羊肉卷400g', N'yangroujuan400g', N'yrj400g', N'肉禽蛋', 32.00, 45.00, N'盒'),
(130, N'鸡腿', N'jitui', N'jt', N'肉禽蛋', 9.50, 14.80, N'斤'),
(131, N'三黄鸡', N'sanhuangji', N'shj', N'肉禽蛋', 16.00, 23.80, N'只'),
(132, N'鸭腿', N'yatui', N'yt', N'肉禽蛋', 10.00, 15.80, N'斤'),
(133, N'咸鸭蛋6枚', N'xianyadan6mei', N'xyd6m', N'肉禽蛋', 9.50, 14.50, N'盒'),
(134, N'松花蛋6枚', N'songhuadan6mei', N'shd6m', N'肉禽蛋', 10.00, 15.00, N'盒'),
(135, N'培根200g', N'peigen200g', N'pg200g', N'肉禽蛋', 15.00, 22.50, N'袋'),
(136, N'牛里脊', N'niuliji', N'nlj', N'肉禽蛋', 38.00, 55.80, N'斤'),
(137, N'思念猪肉白菜水饺500g', N'sinianzhuroubaicaishuijiao500g', N'snzrbcsj500g', N'冷冻食品', 12.00, 17.50, N'袋'),
(138, N'三全灌汤包', N'sanquanguantangbao', N'sqgtb', N'冷冻食品', 8.50, 12.50, N'袋'),
(139, N'思念黑芝麻汤圆400g', N'sinianheizhimatangyuan400g', N'snhzmty400g', N'冷冻食品', 9.00, 13.50, N'袋'),
(140, N'湾仔码头云吞', N'wanzaimatouyuntun', N'wzmtyt', N'冷冻食品', 18.00, 25.90, N'袋'),
(141, N'安井鱼丸', N'anjingyuwan', N'ajyw', N'冷冻食品', 12.00, 17.50, N'袋'),
(142, N'三全荠菜水饺500g', N'sanquanjicaishuijiao500g', N'sqjcsj500g', N'冷冻食品', 12.00, 17.50, N'袋'),
(143, N'安井撒尿牛丸', N'anjingsaniaoniuwan', N'ajsnnw', N'冷冻食品', 15.00, 22.00, N'袋'),
(144, N'海霸王虾饺', N'haibawangxiajiao', N'hbwxj', N'冷冻食品', 16.00, 23.50, N'袋'),
(145, N'龙凤小笼包', N'longfengxiaolongbao', N'lfxlb', N'冷冻食品', 12.00, 18.00, N'袋'),
(146, N'泰森鸡米花', N'taisenjimihua', N'tsjmh', N'冷冻食品', 16.00, 23.80, N'袋'),
(147, N'冷冻薯条', N'lengdongshutiao', N'ldst', N'冷冻食品', 13.00, 19.50, N'袋'),
(148, N'手抓饼', N'shouzhuabing', N'szb', N'冷冻食品', 10.00, 15.50, N'袋'),
(149, N'葱油饼', N'congyoubing', N'cyb', N'冷冻食品', 9.50, 14.50, N'袋'),
(150, N'正新大鸡排', N'zhengxindajipai', N'zxdjp', N'冷冻食品', 11.00, 16.50, N'袋'),
(151, N'吐司面包', N'tusimianbao', N'tsmb', N'烘焙', 6.50, 9.90, N'袋'),
(152, N'全麦吐司', N'quanmaitusi', N'qmts', N'烘焙', 7.50, 11.50, N'袋'),
(153, N'红豆面包', N'hongdoumianbao', N'hdmb', N'烘焙', 4.50, 7.00, N'个'),
(154, N'三明治', N'sanmingzhi', N'smz', N'烘焙', 6.00, 9.50, N'个'),
(155, N'肉松小贝', N'rousongxiaobei', N'rsxb', N'烘焙', 8.00, 12.00, N'盒'),
(156, N'奶油蛋糕卷', N'naiyoudangaojuan', N'nydgj', N'烘焙', 9.00, 13.50, N'盒'),
(157, N'菠萝包', N'boluobao', N'blb', N'烘焙', 4.00, 6.50, N'个'),
(158, N'葡式蛋挞', N'pushidanta', N'psdt', N'烘焙', 6.00, 9.00, N'盒'),
(159, N'手撕面包', N'shousimianbao', N'ssmb', N'烘焙', 6.50, 9.90, N'袋'),
(160, N'老面包', N'laomianbao', N'lmb', N'烘焙', 5.50, 8.00, N'袋'),
(161, N'法棍', N'fagun', N'fg', N'烘焙', 5.00, 8.00, N'根'),
(162, N'牛角包', N'niujiaobao', N'njb', N'烘焙', 6.00, 9.00, N'袋'),
(163, N'青岛啤酒500ml', N'qingdaopijiu500ml', N'qdpj500ml', N'酒水', 3.50, 5.00, N'罐'),
(164, N'雪花勇闯天涯500ml', N'xuehuayongchuangtianya500ml', N'xhycty500ml', N'酒水', 3.00, 4.50, N'罐'),
(165, N'百威啤酒500ml', N'baiweipijiu500ml', N'bwpj500ml', N'酒水', 5.00, 7.00, N'罐'),
(166, N'燕京啤酒500ml', N'yanjingpijiu500ml', N'yjpj500ml', N'酒水', 3.00, 4.50, N'罐'),
(167, N'哈尔滨啤酒500ml', N'haerbinpijiu500ml', N'hebpj500ml', N'酒水', 3.20, 4.80, N'罐'),
(168, N'乌苏啤酒620ml', N'wusupijiu620ml', N'wspj620ml', N'酒水', 5.50, 8.00, N'罐'),
(169, N'科罗娜330ml', N'keluona330ml', N'kln330ml', N'酒水', 5.50, 8.00, N'瓶'),
(170, N'牛栏山二锅头500ml', N'niulanshanerguotou500ml', N'nlsegt500ml', N'酒水', 12.00, 17.50, N'瓶'),
(171, N'江小白100ml', N'jiangxiaobai100ml', N'jxb100ml', N'酒水', 13.00, 19.90, N'瓶'),
(172, N'红星二锅头500ml', N'hongxingerguotou500ml', N'hxegt500ml', N'酒水', 14.00, 20.00, N'瓶'),
(173, N'泸州老窖特曲500ml', N'luzhoulaojiaotequ500ml', N'lzljtq500ml', N'酒水', 88.00, 128.00, N'瓶'),
(174, N'洋河海之蓝480ml', N'yanghehaizhilan480ml', N'yhhzl480ml', N'酒水', 118.00, 168.00, N'瓶'),
(175, N'长城干红750ml', N'changchengganhong750ml', N'ccgh750ml', N'酒水', 38.00, 58.00, N'瓶'),
(176, N'张裕解百纳750ml', N'zhangyujiebaina750ml', N'zyjbn750ml', N'酒水', 68.00, 98.00, N'瓶'),
(177, N'绍兴黄酒500ml', N'shaoxinghuangjiu500ml', N'sxhj500ml', N'酒水', 12.00, 18.00, N'瓶'),
(178, N'中国劲酒125ml', N'zhongguojinjiu125ml', N'zgjj125ml', N'酒水', 12.00, 17.50, N'瓶'),
(179, N'五号电池4粒', N'wuhaodianchi4li', N'whdc4l', N'日用百货', 7.50, 11.00, N'板'),
(180, N'垃圾袋', N'lajidai', N'ljd', N'日用百货', 6.00, 9.50, N'卷'),
(181, N'南孚五号电池2粒', N'nanfuwuhaodianchi2li', N'nfwhdc2l', N'日用百货', 7.00, 10.50, N'板'),
(182, N'一次性纸杯', N'yicixingzhibei', N'ycxzb', N'日用百货', 5.50, 8.50, N'包'),
(183, N'保鲜膜', N'baoxianmo', N'bxm', N'日用百货', 6.00, 9.50, N'卷'),
(184, N'保鲜袋', N'baoxiandai', N'bxd', N'日用百货', 4.50, 7.00, N'包'),
(185, N'插线板', N'chaxianban', N'cxb', N'日用百货', 22.00, 32.00, N'个'),
(186, N'打火机', N'dahuoji', N'dhj', N'日用百货', 0.80, 1.50, N'个'),
(187, N'一次性手套', N'yicixingshoutao', N'ycxst', N'日用百货', 5.00, 8.00, N'盒'),
(188, N'洗碗布', N'xiwanbu', N'xwb', N'日用百货', 3.00, 5.00, N'块'),
(189, N'钢丝球', N'gangsiqiu', N'gsq', N'日用百货', 2.00, 3.50, N'包'),
(190, N'衣架', N'yijia', N'yj', N'日用百货', 6.00, 9.50, N'把'),
(191, N'天堂伞', N'tiantangsan', N'tts', N'日用百货', 28.00, 39.00, N'把'),
(192, N'一次性雨衣', N'yicixingyuyi', N'ycxyy', N'日用百货', 5.00, 8.00, N'件'),
(193, N'七号电池4粒', N'qihaodianchi4li', N'qhdc4l', N'日用百货', 7.50, 11.00, N'板'),
(194, N'棉签200支', N'mianqian200zhi', N'mq200z', N'日用百货', 4.00, 6.50, N'盒'),
(195, N'云南白药牙膏', N'yunnanbaiyaoyagao', N'ynbyyg', N'个人洗护', 18.00, 26.80, N'支'),
(196, N'佳洁士牙膏', N'jiajieshiyagao', N'jjsyg', N'个人洗护', 8.50, 12.50, N'支'),
(197, N'海飞丝洗发水400ml', N'haifeisixifashui400ml', N'hfsxfs400ml', N'个人洗护', 32.00, 45.90, N'瓶'),
(198, N'舒肤佳香皂', N'shufujiaxiangzao', N'sfjxz', N'个人洗护', 4.50, 6.50, N'块'),
(199, N'高露洁牙膏', N'gaolujieyagao', N'gljyg', N'个人洗护', 7.50, 11.50, N'支'),
(200, N'飘柔洗发水400ml', N'piaorouxifashui400ml', N'prxfs400ml', N'个人洗护', 26.00, 38.00, N'瓶'),
(201, N'潘婷洗发水400ml', N'pantingxifashui400ml', N'ptxfs400ml', N'个人洗护', 30.00, 42.00, N'瓶'),
(202, N'多芬沐浴露400ml', N'duofenmuyulu400ml', N'dfmyl400ml', N'个人洗护', 26.00, 36.90, N'瓶'),
(203, N'力士香皂', N'lishixiangzao', N'lsxz', N'个人洗护', 4.00, 6.00, N'块'),
(204, N'清扬洗发水400ml', N'qingyangxifashui400ml', N'qyxfs400ml', N'个人洗护', 34.00, 48.00, N'瓶'),
(205, N'蜂花护发素450ml', N'fenghuahufasu450ml', N'fhhfs450ml', N'个人洗护', 10.00, 15.50, N'瓶'),
(206, N'大宝SOD蜜100ml', N'dabaoSODmi100ml', N'dbSODm100ml', N'个人洗护', 8.50, 13.50, N'瓶'),
(207, N'妮维雅润肤霜75ml', N'niweiyarunfushuang75ml', N'nwyrfs75ml', N'个人洗护', 18.00, 26.00, N'盒'),
(208, N'金号毛巾', N'jinhaomaojin', N'jhmj', N'个人洗护', 12.00, 18.00, N'条'),
(209, N'狮王牙膏', N'shiwangyagao', N'swyg', N'个人洗护', 12.00, 18.50, N'支'),
(210, N'六神花露水195ml', N'liushenhualushui195ml', N'lshls195ml', N'个人洗护', 11.00, 16.50, N'瓶'),
(211, N'洁柔抽纸3包', N'jierouchouzhi3bao', N'jrcz3b', N'家清纸品', 9.50, 13.90, N'提'),
(212, N'维达卷纸10卷', N'weidajuanzhi10juan', N'wdjz10j', N'家清纸品', 18.00, 25.90, N'提'),
(213, N'蓝月亮洗衣液2kg', N'lanyueliangxiyiye2kg', N'lylxyy2kg', N'家清纸品', 26.00, 36.90, N'瓶'),
(214, N'清风抽纸3包', N'qingfengchouzhi3bao', N'qfcz3b', N'家清纸品', 9.00, 13.50, N'提'),
(215, N'心相印抽纸3包', N'xinxiangyinchouzhi3bao', N'xxycz3b', N'家清纸品', 9.50, 14.50, N'提'),
(216, N'立白洗衣液2kg', N'libaixiyiye2kg', N'lbxyy2kg', N'家清纸品', 24.00, 34.90, N'瓶'),
(217, N'雕牌洗洁精1kg', N'diaopaixijiejing1kg', N'dpxjj1kg', N'家清纸品', 8.50, 12.50, N'瓶'),
(218, N'洁柔卷纸10卷', N'jieroujuanzhi10juan', N'jrjz10j', N'家清纸品', 17.00, 24.90, N'提'),
(219, N'清风卷纸10卷', N'qingfengjuanzhi10juan', N'qfjz10j', N'家清纸品', 17.00, 24.50, N'提'),
(220, N'维达湿巾80抽', N'weidashijin80chou', N'wdsj80c', N'家清纸品', 8.50, 12.50, N'包'),
(221, N'厨房纸巾2卷', N'chufangzhijin2juan', N'cfzj2j', N'家清纸品', 8.00, 12.00, N'提'),
(222, N'威猛先生洁厕灵500ml', N'weimengxianshengjieceling500ml', N'wmxsjcl500ml', N'家清纸品', 9.00, 13.50, N'瓶'),
(223, N'滴露洗手液500ml', N'diluxishouye500ml', N'dlxsy500ml', N'家清纸品', 15.00, 22.00, N'瓶'),
(224, N'84消毒液500ml', N'84xiaoduye500ml', N'84xdy500ml', N'家清纸品', 4.50, 7.00, N'瓶'),
(225, N'雀巢速溶咖啡1+2', N'quechaosurongkafei1+2', N'qcsrkf1+2', N'干货冲调', 13.00, 19.50, N'盒'),
(226, N'红枣500g', N'hongzao500g', N'hz500g', N'干货冲调', 15.00, 22.00, N'袋'),
(227, N'枸杞250g', N'gouqi250g', N'gq250g', N'干货冲调', 18.00, 26.00, N'袋'),
(228, N'立顿红茶25包', N'lidunhongcha25bao', N'ldhc25b', N'干货冲调', 12.00, 17.50, N'盒'),
(229, N'蜂蜜500g', N'fengmi500g', N'fm500g', N'干货冲调', 22.00, 32.00, N'瓶'),
(230, N'燕麦片1kg', N'yanmaipian1kg', N'ymp1kg', N'干货冲调', 18.00, 26.50, N'袋'),
(231, N'银耳200g', N'yiner200g', N'ye200g', N'干货冲调', 10.00, 15.50, N'袋'),
(232, N'立顿绿茶25包', N'lidunlvcha25bao', N'ldlc25b', N'干货冲调', 12.00, 17.50, N'盒'),
(233, N'菊花茶50g', N'juhuacha50g', N'jhc50g', N'干货冲调', 8.00, 12.50, N'袋'),
(234, N'莲子250g', N'lianzi250g', N'lz250g', N'干货冲调', 16.00, 24.00, N'袋'),
(235, N'芝麻糊600g', N'zhimahu600g', N'zmh600g', N'干货冲调', 15.00, 22.50, N'袋'),
(236, N'豆奶粉500g', N'dounaifen500g', N'dnf500g', N'干货冲调', 14.00, 20.50, N'袋'),
(237, N'麦斯威尔咖啡', N'maisiweierkafei', N'mswekf', N'干货冲调', 15.00, 22.00, N'盒'),
(238, N'全脂奶粉800g', N'quanzhinaifen800g', N'qznf800g', N'干货冲调', 45.00, 65.00, N'罐'),
(239, N'婴儿纸尿裤', N'yingerzhiniaoku', N'yeznk', N'母婴宠物', 68.00, 98.00, N'包'),
(240, N'婴儿奶粉', N'yingernaifen', N'yenf', N'母婴宠物', 168.00, 238.00, N'罐'),
(241, N'婴儿湿巾80抽', N'yingershijin80chou', N'yesj80c', N'母婴宠物', 9.00, 14.50, N'包'),
(242, N'宠物狗粮2kg', N'chongwugouliang2kg', N'cwgl2kg', N'母婴宠物', 38.00, 55.00, N'袋'),
(243, N'宠物猫粮2kg', N'chongwumaoliang2kg', N'cwml2kg', N'母婴宠物', 42.00, 59.00, N'袋'),
(244, N'猫砂10kg', N'maosha10kg', N'ms10kg', N'母婴宠物', 28.00, 39.90, N'袋'),
(245, N'宠物狗零食', N'chongwugoulingshi', N'cwgls', N'母婴宠物', 15.00, 23.00, N'袋'),
(246, N'宠物猫条', N'chongwumaotiao', N'cwmt', N'母婴宠物', 12.00, 18.50, N'盒');

SET IDENTITY_INSERT Products ON;
INSERT INTO Products (ProductID, ProductName, Pinyin, PinyinInitials, Category, PurchasePrice, SalePrice, Stock, InitialStock, Unit)
SELECT ProductID, ProductName, Pinyin, PinyinInitials, Category, PurchasePrice, SalePrice, 0, 0, Unit
FROM #SeedProducts;
SET IDENTITY_INSERT Products OFF;

-- 商品生成参数：ShelfLifeDays 保质期天数、Weight 销售热度权重（仅数据脚本内部使用）
CREATE TABLE #ProductMeta (ProductID INT PRIMARY KEY, ShelfLifeDays INT NOT NULL, Weight INT NOT NULL);
INSERT INTO #ProductMeta (ProductID, ShelfLifeDays, Weight) VALUES
(1, 270, 55),
(2, 365, 53),
(3, 270, 51),
(4, 270, 49),
(5, 365, 47),
(6, 270, 45),
(7, 270, 43),
(8, 270, 41),
(9, 270, 39),
(10, 365, 37),
(11, 540, 35),
(12, 540, 33),
(13, 540, 31),
(14, 270, 30),
(15, 270, 28),
(16, 270, 26),
(17, 270, 24),
(18, 270, 22),
(19, 270, 20),
(20, 365, 18),
(21, 270, 16),
(22, 540, 14),
(23, 270, 12),
(24, 270, 10),
(25, 180, 46),
(26, 180, 43),
(27, 180, 41),
(28, 180, 38),
(29, 7, 36),
(30, 180, 33),
(31, 180, 31),
(32, 21, 28),
(33, 30, 26),
(34, 30, 23),
(35, 21, 21),
(36, 21, 18),
(37, 180, 16),
(38, 180, 13),
(39, 270, 11),
(40, 180, 8),
(41, 180, 32),
(42, 270, 31),
(43, 270, 30),
(44, 180, 29),
(45, 180, 28),
(46, 270, 27),
(47, 180, 26),
(48, 270, 25),
(49, 180, 24),
(50, 270, 23),
(51, 270, 22),
(52, 270, 20),
(53, 270, 19),
(54, 270, 18),
(55, 180, 17),
(56, 180, 16),
(57, 180, 15),
(58, 270, 14),
(59, 270, 13),
(60, 365, 12),
(61, 270, 11),
(62, 180, 10),
(63, 180, 9),
(64, 180, 8),
(65, 180, 7),
(66, 270, 6),
(67, 180, 22),
(68, 180, 21),
(69, 180, 20),
(70, 180, 18),
(71, 180, 17),
(72, 180, 16),
(73, 180, 15),
(74, 270, 14),
(75, 365, 12),
(76, 180, 11),
(77, 180, 10),
(78, 180, 9),
(79, 180, 8),
(80, 180, 6),
(81, 270, 5),
(82, 365, 4),
(83, 540, 20),
(84, 365, 19),
(85, 540, 18),
(86, 540, 17),
(87, 365, 16),
(88, 365, 15),
(89, 540, 14),
(90, 365, 13),
(91, 540, 12),
(92, 540, 11),
(93, 540, 10),
(94, 720, 9),
(95, 540, 8),
(96, 540, 7),
(97, 365, 6),
(98, 365, 6),
(99, 365, 5),
(100, 365, 4),
(101, 45, 50),
(102, 7, 48),
(103, 12, 46),
(104, 12, 44),
(105, 30, 42),
(106, 15, 40),
(107, 20, 38),
(108, 4, 36),
(109, 3, 34),
(110, 2, 32),
(111, 30, 30),
(112, 45, 29),
(113, 15, 27),
(114, 30, 25),
(115, 12, 23),
(116, 30, 21),
(117, 30, 19),
(118, 12, 17),
(119, 15, 15),
(120, 20, 13),
(121, 15, 11),
(122, 7, 9),
(123, 12, 38),
(124, 30, 36),
(125, 4, 33),
(126, 12, 31),
(127, 12, 28),
(128, 15, 26),
(129, 90, 24),
(130, 12, 21),
(131, 12, 19),
(132, 15, 16),
(133, 60, 14),
(134, 60, 12),
(135, 90, 9),
(136, 15, 7),
(137, 270, 15),
(138, 270, 14),
(139, 270, 13),
(140, 270, 12),
(141, 270, 11),
(142, 270, 10),
(143, 270, 9),
(144, 270, 8),
(145, 270, 7),
(146, 270, 6),
(147, 270, 6),
(148, 270, 5),
(149, 270, 4),
(150, 270, 3),
(151, 5, 18),
(152, 12, 17),
(153, 12, 15),
(154, 3, 14),
(155, 12, 13),
(156, 12, 11),
(157, 12, 10),
(158, 12, 9),
(159, 15, 7),
(160, 15, 6),
(161, 12, 5),
(162, 12, 3),
(163, 360, 12),
(164, 360, 11),
(165, 360, 11),
(166, 360, 10),
(167, 360, 9),
(168, 360, 9),
(169, 360, 8),
(170, 720, 7),
(171, 720, 7),
(172, 720, 6),
(173, 720, 5),
(174, 720, 5),
(175, 720, 4),
(176, 720, 3),
(177, 720, 3),
(178, 720, 2),
(179, 720, 10),
(180, 720, 9),
(181, 720, 9),
(182, 720, 8),
(183, 720, 8),
(184, 720, 7),
(185, 720, 7),
(186, 720, 6),
(187, 720, 6),
(188, 720, 5),
(189, 720, 5),
(190, 720, 4),
(191, 720, 3),
(192, 720, 3),
(193, 720, 2),
(194, 720, 2),
(195, 720, 12),
(196, 720, 11),
(197, 720, 11),
(198, 720, 10),
(199, 720, 9),
(200, 720, 9),
(201, 720, 8),
(202, 720, 7),
(203, 720, 7),
(204, 720, 6),
(205, 720, 5),
(206, 720, 5),
(207, 720, 4),
(208, 720, 3),
(209, 720, 3),
(210, 720, 2),
(211, 720, 14),
(212, 720, 13),
(213, 720, 12),
(214, 720, 11),
(215, 720, 10),
(216, 720, 10),
(217, 720, 9),
(218, 720, 8),
(219, 720, 7),
(220, 720, 6),
(221, 720, 5),
(222, 720, 4),
(223, 720, 3),
(224, 720, 3),
(225, 540, 8),
(226, 365, 7),
(227, 365, 7),
(228, 540, 6),
(229, 540, 6),
(230, 365, 5),
(231, 365, 5),
(232, 540, 4),
(233, 365, 4),
(234, 365, 3),
(235, 365, 3),
(236, 365, 2),
(237, 540, 2),
(238, 540, 2),
(239, 540, 6),
(240, 540, 5),
(241, 540, 5),
(242, 365, 4),
(243, 365, 3),
(244, 365, 2),
(245, 365, 2),
(246, 365, 2);

-- ---------- 2. 用户（演示账号：admin/123 管理员，cashier/123 收银员） ----------
INSERT INTO Users (Username, Password, Role) VALUES
(N'admin',   N'123', N'管理员'),
(N'cashier', N'123', N'收银员');

-- ---------- 3. 公共数字辅助表 1..500 ----------
CREATE TABLE #Tally (N INT PRIMARY KEY);
;WITH cte AS (SELECT 1 AS N UNION ALL SELECT N + 1 FROM cte WHERE N < 500)
INSERT INTO #Tally (N) SELECT N FROM cte OPTION (MAXRECURSION 0);

-- 全年日期及每日订单量：工作日约 180 单、周末约 260 单，春节/暑期/年末旺季上浮并带 ±10% 波动
CREATE TABLE #Days (DayDate DATE PRIMARY KEY, DayIdx INT, OrderCnt INT);
;WITH d AS (SELECT 0 AS i UNION ALL SELECT i + 1 FROM d WHERE i < 364)
INSERT INTO #Days (DayDate, DayIdx, OrderCnt)
SELECT DATEADD(DAY, i, @StartDate), i,
       CAST(
           (CASE WHEN DATEDIFF(DAY, '2023-01-01', DATEADD(DAY, i, @StartDate)) % 7 IN (0, 6) THEN 260 ELSE 180 END)
           * (CASE WHEN MONTH(DATEADD(DAY, i, @StartDate)) IN (1, 2) THEN 1.16
                   WHEN MONTH(DATEADD(DAY, i, @StartDate)) IN (6, 7, 8) THEN 1.10
                   WHEN MONTH(DATEADD(DAY, i, @StartDate)) IN (11, 12) THEN 1.08
                   ELSE 1.00 END)
           * (1.0 + (ABS(CAST(CHECKSUM(DATEADD(DAY, i, @StartDate)) AS BIGINT)) % 21 - 10) / 100.0)
       AS INT)
FROM d OPTION (MAXRECURSION 400);

-- ---------- 4. 生成近一年销售单（约 7.8 万笔） ----------
CREATE TABLE #Orders (
    SaleKey INT IDENTITY(1,1) PRIMARY KEY,
    SaleID INT NULL,
    SaleTime DATETIME NOT NULL,
    PayMethod NVARCHAR(20) NOT NULL,
    CustomerCount INT NOT NULL,
    Operator NVARCHAR(20) NOT NULL,
    ItemSlots TINYINT NOT NULL
);

INSERT INTO #Orders (SaleTime, PayMethod, CustomerCount, Operator, ItemSlots)
SELECT
    CASE WHEN d.DayDate = @Today THEN
             DATEADD(SECOND,
                     ABS(CAST(CHECKSUM(NEWID(), d.DayIdx, t.N, 1) AS BIGINT)) %
                     CASE WHEN DATEDIFF(SECOND, DATEADD(HOUR, 8, CAST(@Today AS DATETIME)), GETDATE()) > 600
                          THEN DATEDIFF(SECOND, DATEADD(HOUR, 8, CAST(@Today AS DATETIME)), GETDATE())
                          ELSE 600 END,
                     DATEADD(HOUR, 8, CAST(d.DayDate AS DATETIME)))
         ELSE DATEADD(SECOND, ABS(CAST(CHECKSUM(NEWID(), d.DayIdx, t.N, 1) AS BIGINT)) % 50400,
                      DATEADD(HOUR, 8, CAST(d.DayDate AS DATETIME)))
    END,
    CASE WHEN ABS(CAST(CHECKSUM(NEWID(), d.DayIdx, t.N, 2) AS BIGINT)) % 100 < 30 THEN N'现金'
         WHEN ABS(CAST(CHECKSUM(NEWID(), d.DayIdx, t.N, 2) AS BIGINT)) % 100 < 74 THEN N'微信'
         ELSE N'支付宝' END,
    CASE WHEN ABS(CAST(CHECKSUM(NEWID(), d.DayIdx, t.N, 3) AS BIGINT)) % 100 < 46 THEN 1
         WHEN ABS(CAST(CHECKSUM(NEWID(), d.DayIdx, t.N, 3) AS BIGINT)) % 100 < 78 THEN 2
         WHEN ABS(CAST(CHECKSUM(NEWID(), d.DayIdx, t.N, 3) AS BIGINT)) % 100 < 93 THEN 3
         ELSE 4 END,
    CASE WHEN ABS(CAST(CHECKSUM(NEWID(), d.DayIdx, t.N, 4) AS BIGINT)) % 100 < 95 THEN N'cashier'
         ELSE N'admin' END,
    CASE WHEN ABS(CAST(CHECKSUM(NEWID(), d.DayIdx, t.N, 5) AS BIGINT)) % 100 < 6 THEN 1
         WHEN ABS(CAST(CHECKSUM(NEWID(), d.DayIdx, t.N, 5) AS BIGINT)) % 100 < 34 THEN 2
         WHEN ABS(CAST(CHECKSUM(NEWID(), d.DayIdx, t.N, 5) AS BIGINT)) % 100 < 66 THEN 3
         WHEN ABS(CAST(CHECKSUM(NEWID(), d.DayIdx, t.N, 5) AS BIGINT)) % 100 < 88 THEN 4
         ELSE 5 END
FROM #Days d
JOIN #Tally t ON t.N <= d.OrderCnt;

-- 销售单号按销售时间先后编号：时间越晚单号越大，列表按时间倒序时单号同样递减
;WITH numbered AS (
    SELECT SaleKey, ROW_NUMBER() OVER (ORDER BY SaleTime ASC, SaleKey ASC) AS NewSaleID FROM #Orders
)
UPDATE o SET o.SaleID = n.NewSaleID
FROM #Orders o JOIN numbered n ON n.SaleKey = o.SaleKey;

SET IDENTITY_INSERT SalesOrders ON;
INSERT INTO SalesOrders (SaleID, TotalAmount, PayMethod, CustomerCount, SaleTime, Operator)
SELECT SaleID, 0, PayMethod, CustomerCount, SaleTime, Operator FROM #Orders ORDER BY SaleID;
SET IDENTITY_INSERT SalesOrders OFF;

-- ---------- 5. 生成销售明细（按商品热度权重随机选品，同单同商品合并） ----------
CREATE TABLE #Ticket (TicketNo INT IDENTITY(1,1) PRIMARY KEY, ProductID INT NOT NULL);
INSERT INTO #Ticket (ProductID)
SELECT m.ProductID
FROM #ProductMeta m
JOIN #Tally t ON t.N <= m.Weight
ORDER BY m.ProductID, t.N;
DECLARE @TicketTotal INT = (SELECT COUNT(*) FROM #Ticket);

CREATE TABLE #RawSlots (SaleID INT NOT NULL, Slot TINYINT NOT NULL, TicketNo INT NOT NULL, Quantity INT NOT NULL);
INSERT INTO #RawSlots (SaleID, Slot, TicketNo, Quantity)
SELECT o.SaleID, s.N,
       (ABS(CAST(CHECKSUM(NEWID(), o.SaleID, s.N, 7) AS BIGINT)) % @TicketTotal) + 1,
       CASE WHEN ABS(CAST(CHECKSUM(NEWID(), o.SaleID, s.N, 8) AS BIGINT)) % 100 < 74 THEN 1
            WHEN ABS(CAST(CHECKSUM(NEWID(), o.SaleID, s.N, 8) AS BIGINT)) % 100 < 94 THEN 2
            ELSE 3 END
FROM #Orders o
JOIN #Tally s ON s.N <= o.ItemSlots;

INSERT INTO SaleItems (SaleID, ProductID, Quantity, UnitPrice, SubTotal)
SELECT rs.SaleID, tk.ProductID, SUM(rs.Quantity), p.SalePrice,
       CAST(SUM(rs.Quantity) * p.SalePrice AS DECIMAL(12,2))
FROM #RawSlots rs
JOIN #Ticket tk ON tk.TicketNo = rs.TicketNo
JOIN Products p ON p.ProductID = tk.ProductID
GROUP BY rs.SaleID, tk.ProductID, p.SalePrice
ORDER BY rs.SaleID, tk.ProductID;

-- 销售单总额 = 明细小计之和
UPDATE so
SET TotalAmount = x.TotalAmount
FROM SalesOrders so
JOIN (SELECT SaleID, SUM(SubTotal) AS TotalAmount FROM SaleItems GROUP BY SaleID) x ON x.SaleID = so.SaleID;

-- ---------- 6. 退款记录（约 1% 的销售明细产生退货，每笔退 1 件） ----------
-- 退款原因按 6 个常用标签均匀分布（原“口感不佳”不属于超市责任，已删除）：
--   质量问题（变质/异味/异物）/ 商品破损 / 临期退货 → 超市责任，直接退款且退回商品不可上架（Restock=0）
--   少发漏发 → 超市差错，非质量问题，可重新上架（Restock=1）
--   买错商品 / 顾客反悔 → 顾客原因，商品完好可重新上架（Restock=1）
;WITH picked AS (
    SELECT si.SaleID, si.ProductID, si.UnitPrice, so.SaleTime,
           ABS(CAST(CHECKSUM(NEWID(), si.ItemID, 21) AS BIGINT)) AS RV,
           ABS(CAST(CHECKSUM(NEWID(), si.ItemID, 22) AS BIGINT)) AS RV2  -- 独立随机数，避免与 RV 的取模相互影响
    FROM SaleItems si
    JOIN SalesOrders so ON so.SaleID = si.SaleID
),
calc AS (
    SELECT p.SaleID, p.ProductID, p.UnitPrice,
           CASE p.RV2 % 6 WHEN 0 THEN N'质量问题' WHEN 1 THEN N'商品破损' WHEN 2 THEN N'临期退货'
                          WHEN 3 THEN N'买错商品' WHEN 4 THEN N'少发漏发'
                          ELSE N'顾客反悔' END AS Reason,
           CASE WHEN p.RV2 % 6 <= 2 THEN N'质量问题'
                WHEN p.RV2 % 6 = 4 THEN N'超市差错'
                ELSE N'顾客原因' END AS ReasonCategory,
           CAST(CASE WHEN p.RV2 % 6 <= 2 THEN 0 ELSE 1 END AS BIT) AS Restock,
           CASE (p.RV / 100) % 10 WHEN 2 THEN N'admin' ELSE N'cashier' END AS Operator,
           CASE WHEN DATEADD(HOUR, 2 + (p.RV % 46), p.SaleTime) > GETDATE()
                THEN GETDATE()
                ELSE DATEADD(HOUR, 2 + (p.RV % 46), p.SaleTime) END AS RefundTime
    FROM picked p
    WHERE p.RV % 100 < 1
)
SELECT ROW_NUMBER() OVER (ORDER BY RefundTime ASC, SaleID ASC, ProductID ASC) AS RefundID,
       SaleID, ProductID, 1 AS Quantity, UnitPrice AS RefundAmount, Reason, ReasonCategory, Restock, Operator, RefundTime
INTO #RefundSeed
FROM calc;

-- 退款编号按退款时间先后编号，保证按时间倒序查看退款列表时退款ID同样递减
SET IDENTITY_INSERT Refunds ON;
INSERT INTO Refunds (RefundID, SaleID, ProductID, Quantity, RefundAmount, Reason, ReasonCategory, Restock, Operator, RefundTime)
SELECT RefundID, SaleID, ProductID, Quantity, RefundAmount, Reason, ReasonCategory, Restock, Operator, RefundTime
FROM #RefundSeed ORDER BY RefundID;
SET IDENTITY_INSERT Refunds OFF;

-- ---------- 7. 库存调整流水（约 72 笔盘盈 / 报损） ----------
CREATE TABLE #Adj (
    ProductID INT NOT NULL,
    Quantity INT NOT NULL,
    Reason NVARCHAR(100) NOT NULL,
    Operator NVARCHAR(20) NOT NULL,
    AdjustTime DATETIME NOT NULL
);
;WITH k AS (SELECT 0 AS n UNION ALL SELECT n + 1 FROM k WHERE n < 71),
adj AS (
    SELECT n,
           1 + (ABS(CAST(CHECKSUM(NEWID(), n, 31) AS BIGINT)) % 246) AS ProductID,
           3 + n * 5 AS DayIdx,
           ABS(CAST(CHECKSUM(NEWID(), n, 32) AS BIGINT)) AS RV
    FROM k
)
INSERT INTO #Adj (ProductID, Quantity, Reason, Operator, AdjustTime)
SELECT a.ProductID,
       CASE WHEN a.RV % 100 < 76 THEN -(1 + CAST(a.RV % 4 AS INT)) ELSE 1 + CAST(a.RV % 3 AS INT) END,
       CASE WHEN a.RV % 100 < 76 THEN
                CASE a.RV % 4 WHEN 0 THEN N'包装破损报损' WHEN 1 THEN N'盘点盘亏' WHEN 2 THEN N'临期报损' ELSE N'变质报损' END
            ELSE
                CASE a.RV % 3 WHEN 0 THEN N'盘点盘盈' WHEN 1 THEN N'称重误差调整' ELSE N'退货验收入库' END
       END,
       CASE WHEN a.RV % 5 = 0 THEN N'cashier' ELSE N'admin' END,
       DATEADD(HOUR, 10 + CAST(a.RV % 8 AS INT), CAST(DATEADD(DAY, a.DayIdx, @StartDate) AS DATETIME))
FROM adj a;

-- 质量问题类退款不可上架：按“退款回补 +1、自动报损 −1”记账，生成退货下架报损流水，保证库存净不变且账实勾稽成立
INSERT INTO #Adj (ProductID, Quantity, Reason, Operator, AdjustTime)
SELECT rf.ProductID, -rf.Quantity,
       N'退货下架报损（退款 #' + CAST(rf.RefundID AS NVARCHAR(10)) + N'）',
       rf.Operator, DATEADD(MINUTE, 5, rf.RefundTime)
FROM Refunds rf
WHERE rf.Restock = 0;

INSERT INTO StockAdjustments (ProductID, Quantity, Reason, Operator, AdjustTime)
SELECT ProductID, Quantity, Reason, Operator, AdjustTime FROM #Adj ORDER BY AdjustTime;

-- ---------- 8. 制定库存计划：目标期末库存、总进货量、期初库存 ----------
-- 少量演示商品指定为低库存/售罄（触发看板低库存预警与收银台售罄状态）
CREATE TABLE #LowStock (ProductID INT PRIMARY KEY, FinalStock INT NOT NULL);
INSERT INTO #LowStock (ProductID, FinalStock) VALUES
(41, 7),
(25, 6),
(151, 3),
(101, 9),
(42, 4),
(163, 8),
(3, 0);

CREATE TABLE #Plan (
    ProductID INT PRIMARY KEY,
    FinalStock INT NOT NULL,
    PurchaseQty INT NOT NULL,
    InitialStock INT NOT NULL,
    SoldQty INT NOT NULL,
    RefundQty INT NOT NULL,
    AdjQty INT NOT NULL
);

INSERT INTO #Plan (ProductID, FinalStock, PurchaseQty, InitialStock, SoldQty, RefundQty, AdjQty)
SELECT p.ProductID, f.FinalStock, fin.PurchaseQty, fin.InitialStock, s.SoldQty, r.RefundQty, a.AdjQty
FROM Products p
CROSS APPLY (SELECT ISNULL(SUM(si.Quantity), 0) AS SoldQty FROM SaleItems si WHERE si.ProductID = p.ProductID) s
CROSS APPLY (SELECT ISNULL(SUM(rf.Quantity), 0) AS RefundQty FROM Refunds rf WHERE rf.ProductID = p.ProductID) r
CROSS APPLY (SELECT ISNULL(SUM(ad.Quantity), 0) AS AdjQty FROM #Adj ad WHERE ad.ProductID = p.ProductID) a
CROSS APPLY (
    SELECT CASE WHEN ls.FinalStock IS NOT NULL THEN ls.FinalStock
                WHEN ((s.SoldQty - r.RefundQty) / 365.0) * (6 + (p.ProductID % 4)) < 12
                     THEN 12 + (p.ProductID % 5)
                ELSE CAST(((s.SoldQty - r.RefundQty) / 365.0) * (6 + (p.ProductID % 4)) AS INT) END AS FinalStock
    FROM (SELECT 1 AS x) dummy
    LEFT JOIN #LowStock ls ON ls.ProductID = p.ProductID
) f
CROSS APPLY (
    SELECT CAST(FLOOR((s.SoldQty - r.RefundQty) * (0.855 + (p.ProductID % 6) * 0.012)) AS INT) AS PDef
) pd
CROSS APPLY (
    SELECT f.FinalStock + (s.SoldQty - r.RefundQty) - pd.PDef - a.AdjQty AS ICalc
) ic
CROSS APPLY (
    SELECT CASE WHEN ic.ICalc < 0 THEN f.FinalStock + (s.SoldQty - r.RefundQty) - a.AdjQty ELSE pd.PDef END AS PurchaseQty,
           CASE WHEN ic.ICalc < 0 THEN 0 ELSE ic.ICalc END AS InitialStock
) fin;

UPDATE p
SET p.Stock = pl.FinalStock, p.InitialStock = pl.InitialStock
FROM Products p
JOIN #Plan pl ON pl.ProductID = p.ProductID;

-- ---------- 9. 生成近一年进货单与进货明细 ----------
-- 生鲜/乳品/肉禽蛋/烘焙每周配送 2 次（最近一次为 2 天前，用于临期预警）；其余分类每周 1 次
CREATE TABLE #Suppliers (
    Category NVARCHAR(30) PRIMARY KEY,
    Supplier NVARCHAR(50) NOT NULL,
    PerWeek INT NOT NULL,
    Offset1 INT NOT NULL,
    Offset2 INT NULL
);
INSERT INTO #Suppliers (Category, Supplier, PerWeek, Offset1, Offset2) VALUES
(N'饮料',       N'济南饮品配送中心',   1, 1, NULL),
(N'乳品',       N'齐鲁乳业冷链配送',   2, 2, 5),
(N'零食',       N'鲁中休闲食品批发',   1, 2, NULL),
(N'方便食品',   N'泉城方便食品商行',   1, 3, NULL),
(N'粮油调味',   N'鲁花粮油调味配送',   1, 0, NULL),
(N'生鲜果蔬',   N'绿源生鲜果蔬基地',   2, 2, 5),
(N'肉禽蛋',     N'顺鑫肉禽蛋配送',     2, 2, 5),
(N'冷冻食品',   N'海联冷冻食品配送',   1, 1, NULL),
(N'烘焙',       N'麦香烘焙食品坊',     2, 2, 5),
(N'酒水',       N'鲁酒酒水商贸',       1, 4, NULL),
(N'日用百货',   N'恒信日用百货批发',   1, 2, NULL),
(N'个人洗护',   N'悦美洗护用品商行',   1, 3, NULL),
(N'家清纸品',   N'洁净家清纸品配送',   1, 1, NULL),
(N'干货冲调',   N'茗香干货冲调商行',   1, 0, NULL),
(N'母婴宠物',   N'贝宠母婴宠物用品',   1, 4, NULL);

CREATE TABLE #Cal (
    Category NVARCHAR(30) NOT NULL,
    DeliveryIdx INT NOT NULL,
    DeliveryDate DATE NOT NULL
);
-- 每周 1 次
INSERT INTO #Cal (Category, DeliveryIdx, DeliveryDate)
SELECT s.Category, t.N - 1, DATEADD(DAY, (t.N - 1) * 7 + s.Offset1, @StartDate)
FROM #Suppliers s
JOIN #Tally t ON t.N <= 52
WHERE s.PerWeek = 1;
-- 每周 2 次
INSERT INTO #Cal (Category, DeliveryIdx, DeliveryDate)
SELECT s.Category, (t.N - 1) * 2, DATEADD(DAY, (t.N - 1) * 7 + s.Offset1, @StartDate)
FROM #Suppliers s
JOIN #Tally t ON t.N <= 52
WHERE s.PerWeek = 2;
INSERT INTO #Cal (Category, DeliveryIdx, DeliveryDate)
SELECT s.Category, (t.N - 1) * 2 + 1, DATEADD(DAY, (t.N - 1) * 7 + s.Offset2, @StartDate)
FROM #Suppliers s
JOIN #Tally t ON t.N <= 52
WHERE s.PerWeek = 2;

CREATE TABLE #DeliveryCnt (Category NVARCHAR(30) PRIMARY KEY, Cnt INT NOT NULL);
INSERT INTO #DeliveryCnt (Category, Cnt) SELECT Category, COUNT(*) FROM #Cal GROUP BY Category;

CREATE TABLE #Deliveries (
    Supplier NVARCHAR(50) NOT NULL,
    DeliveryDate DATE NOT NULL,
    ProductID INT NOT NULL,
    Quantity INT NOT NULL,
    UnitPrice DECIMAL(10,2) NOT NULL,
    ProduceDate DATE NOT NULL,
    ShelfLifeDays INT NOT NULL
);

;WITH split AS (
    SELECT s.Supplier, c.DeliveryDate, p.ProductID, p.PurchasePrice, m.ShelfLifeDays,
           pl.PurchaseQty, c.DeliveryIdx, dc.Cnt,
           pl.PurchaseQty / dc.Cnt AS BaseQty,
           pl.PurchaseQty % dc.Cnt AS Remainder
    FROM #Plan pl
    JOIN Products p ON p.ProductID = pl.ProductID
    JOIN #ProductMeta m ON m.ProductID = p.ProductID
    JOIN #Suppliers s ON s.Category = p.Category
    JOIN #Cal c ON c.Category = p.Category
    JOIN #DeliveryCnt dc ON dc.Category = p.Category
)
INSERT INTO #Deliveries (Supplier, DeliveryDate, ProductID, Quantity, UnitPrice, ProduceDate, ShelfLifeDays)
SELECT sp.Supplier, sp.DeliveryDate, sp.ProductID,
       sp.BaseQty + CASE WHEN sp.DeliveryIdx >= sp.Cnt - sp.Remainder THEN 1 ELSE 0 END,
       sp.PurchasePrice,
       DATEADD(DAY, -(ABS(CAST(CHECKSUM(NEWID(), sp.ProductID, sp.DeliveryIdx, 41) AS BIGINT)) % 2), sp.DeliveryDate),
       sp.ShelfLifeDays
FROM split sp
WHERE sp.BaseQty + CASE WHEN sp.DeliveryIdx >= sp.Cnt - sp.Remainder THEN 1 ELSE 0 END > 0;

CREATE TABLE #POMap (
    OrderID INT PRIMARY KEY,
    Supplier NVARCHAR(50) NOT NULL,
    OrderDate DATE NOT NULL,
    OrderTime DATETIME NOT NULL,
    TotalAmount DECIMAL(12,2) NOT NULL,
    Operator NVARCHAR(20) NOT NULL
);
;WITH po_raw AS (
    SELECT d.Supplier, d.DeliveryDate AS OrderDate,
           DATEADD(MINUTE, 30 + CAST(ABS(CAST(CHECKSUM(d.Supplier, d.DeliveryDate, 51) AS BIGINT)) % 90 AS INT),
                   DATEADD(HOUR, 7, CAST(d.DeliveryDate AS DATETIME))) AS OrderTime,
           CAST(SUM(d.Quantity * d.UnitPrice) AS DECIMAL(12,2)) AS TotalAmount,
           CASE WHEN ABS(CAST(CHECKSUM(d.Supplier, d.DeliveryDate, 52) AS BIGINT)) % 4 = 0 THEN N'cashier' ELSE N'admin' END AS Operator
    FROM #Deliveries d
    GROUP BY d.Supplier, d.DeliveryDate
)
INSERT INTO #POMap (OrderID, Supplier, OrderDate, OrderTime, TotalAmount, Operator)
SELECT ROW_NUMBER() OVER (ORDER BY OrderTime ASC, Supplier ASC, OrderDate ASC),
       Supplier, OrderDate, OrderTime, TotalAmount, Operator
FROM po_raw;

-- 进货单号按进货时间先后编号
SET IDENTITY_INSERT PurchaseOrders ON;
INSERT INTO PurchaseOrders (OrderID, Supplier, TotalAmount, Operator, OrderTime)
SELECT OrderID, Supplier, TotalAmount, Operator, OrderTime FROM #POMap ORDER BY OrderID;
SET IDENTITY_INSERT PurchaseOrders OFF;

INSERT INTO PurchaseItems (OrderID, ProductID, Quantity, UnitPrice, ProduceDate, ShelfLifeDays)
SELECT pm.OrderID, d.ProductID, d.Quantity, d.UnitPrice, d.ProduceDate, d.ShelfLifeDays
FROM #Deliveries d
JOIN #POMap pm ON pm.Supplier = d.Supplier AND pm.OrderDate = d.DeliveryDate
ORDER BY pm.OrderID, d.ProductID;

-- ---------- 10. 数据规模汇总 ----------
SELECT
    (SELECT COUNT(*) FROM Products) AS 商品数,
    (SELECT COUNT(DISTINCT Category) FROM Products) AS 分类数,
    (SELECT COUNT(*) FROM SalesOrders) AS 销售单数,
    (SELECT COUNT(*) FROM SaleItems) AS 销售明细数,
    (SELECT SUM(CustomerCount) FROM SalesOrders) AS 年客流,
    (SELECT COUNT(*) FROM Refunds) AS 退款笔数,
    (SELECT COUNT(*) FROM PurchaseOrders) AS 进货单数,
    (SELECT COUNT(*) FROM PurchaseItems) AS 进货明细数,
    (SELECT COUNT(*) FROM StockAdjustments) AS 调整流水数;
GO
