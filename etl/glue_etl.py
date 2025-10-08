import sys
from awsglue.transforms import *
from awsglue.utils import getResolvedOptions
from pyspark.context import SparkContext
from awsglue.context import GlueContext
from awsglue.job import Job
from awsglue.dynamicframe import DynamicFrame
from pyspark.sql import functions as F
from pyspark.sql.window import Window

# Inicializar contexto Glue e Spark
sc = SparkContext()
glueContext = GlueContext(sc)
spark = glueContext.spark_session
job = Job(glueContext)

# Parâmetros do job
args = getResolvedOptions(sys.argv, ['JOB_NAME', 'source_path', 'target_silver_path', 'target_gold_path'])
job.init(args['JOB_NAME'], args)

# Caminhos de origem e destino
source_path = args['source_path']  # s3://bucket/b3/bronze/
silver_path = args['target_silver_path']  # s3://bucket/b3/silver/
gold_path = args['target_gold_path']  # s3://bucket/b3/gold/

# Ler dados da camada bronze
print(f"Lendo dados da camada bronze: {source_path}")
bronze_dyf = glueContext.create_dynamic_frame.from_options(
    connection_type="s3",
    connection_options={
        "paths": [source_path],
        "recurse": True
    },
    format="parquet"
)

# Converter para DataFrame para facilitar as transformações
bronze_df = bronze_dyf.toDF()
print(f"Número de registros na camada bronze: {bronze_df.count()}")

# Mostrar schema
print("Schema dos dados bronze:")
bronze_df.printSchema()

# Transformação A: Agregação/Sumarização por ticker e trade_date
print("Aplicando transformação A: Agregação/Sumarização")
agg_df = bronze_df.groupBy("ticker", "trade_date").agg(
    F.avg("open").alias("avg_open"),
    F.avg("close").alias("avg_close"),
    F.max("high").alias("max_high"),
    F.min("low").alias("min_low"),
    F.sum("volume").alias("total_volume")
)

# Transformação B: Renomear colunas
print("Aplicando transformação B: Renomear colunas")
silver_df = agg_df.withColumnRenamed("avg_open", "price_open") \
                .withColumnRenamed("avg_close", "price_close") \
                .withColumnRenamed("max_high", "price_high") \
                .withColumnRenamed("min_low", "price_low") \
                .withColumnRenamed("total_volume", "vol_traded")

# Salvar na camada silver
print(f"Salvando dados na camada silver: {silver_path}")
silver_dyf = DynamicFrame.fromDF(silver_df, glueContext, "silver_dyf")
silver_sink = glueContext.getSink(
    path=silver_path,
    connection_type="s3",
    updateBehavior="UPDATE_IN_DATABASE",
    partitionKeys=["trade_date", "ticker"],
    compression="snappy",
    enableUpdateCatalog=True
)
silver_sink.setCatalogInfo(
    catalogDatabase="b3_stocks",
    catalogTableName="silver_stocks"
)
silver_sink.setFormat("parquet")
silver_sink.writeFrame(silver_dyf)

# Transformação C: Cálculos com datas e janelas
print("Aplicando transformação C: Cálculos com datas e janelas")

# Ordenar por ticker e data para cálculos de janela
window_spec = Window.partitionBy("ticker").orderBy("trade_date")

# Calcular features
gold_df = silver_df \
    .withColumn("ret_1d", (F.col("price_close") / F.lag("price_close", 1).over(window_spec)) - 1) \
    .withColumn("ret_5d", (F.col("price_close") / F.lag("price_close", 5).over(window_spec)) - 1) \
    .withColumn("ma_5", F.avg("price_close").over(window_spec.rowsBetween(-4, 0))) \
    .withColumn("ma_10", F.avg("price_close").over(window_spec.rowsBetween(-9, 0))) \
    .withColumn("vol_10", F.stddev("ret_1d").over(window_spec.rowsBetween(-9, 0))) \
    .withColumn("high_low_spread", (F.col("price_high") - F.col("price_low")) / F.col("price_close")) \
    .withColumn("day_of_week", F.dayofweek(F.col("trade_date"))) \
    .withColumn("diff_days", F.datediff(F.col("trade_date"), F.lag("trade_date", 1).over(window_spec))) \
    .withColumn("y_target", F.lead("ret_1d", 1).over(window_spec))

# Salvar na camada gold
print(f"Salvando dados na camada gold: {gold_path}")
gold_dyf = DynamicFrame.fromDF(gold_df, glueContext, "gold_dyf")
gold_sink = glueContext.getSink(
    path=gold_path,
    connection_type="s3",
    updateBehavior="UPDATE_IN_DATABASE",
    partitionKeys=["trade_date", "ticker"],
    compression="snappy",
    enableUpdateCatalog=True
)
gold_sink.setCatalogInfo(
    catalogDatabase="b3_stocks",
    catalogTableName="gold_stocks"
)
gold_sink.setFormat("parquet")
gold_sink.writeFrame(gold_dyf)

# Estatísticas finais
print(f"Número de registros na camada silver: {silver_df.count()}")
print(f"Número de registros na camada gold: {gold_df.count()}")

# Finalizar job
job.commit()